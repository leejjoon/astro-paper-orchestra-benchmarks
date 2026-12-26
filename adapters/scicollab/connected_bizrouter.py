"""K3s smoke tests for the paid benchmark path. Only a fake HTTP transport and dummy key."""

import json
import os
import secrets
from pathlib import Path

import httpx
import pytest
from integrations.scicollab.tests.connected import worker_identity  # noqa: F401
from integrations.scicollab.tests.test_outline import FIXTURE
from integrations.scicollab.tests.test_staged_outline import body, research
from scicollab.bizrouter import ENDPOINT, HybridBizRouter
from scicollab.model_providers import BizRouterPolicy, ModelConfig, ProviderConfig

from adapters.scicollab import bizrouter, live
from benchmarks.outline.report import load_results, summary
from benchmarks.outline.view import render


@pytest.mark.skipif(os.getenv("SCICOLLAB_TEST_K3S") != "1", reason="requires local K3s services")
@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", ["v2", "v3", "lost-second", "bad-query", "v3.1"])
async def test_mock_bizrouter(
    scenario,
    identities,
    keys,
    workspace,
    admin,
    worker_identity,  # noqa: F811
    caplog,
    monkeypatch,
    tmp_path,
):
    staged = scenario != "v2"
    version = "v3" if staged else "v2"
    caps = {bizrouter.capability(v) for v in bizrouter.VERSIONS}
    cfg = ModelConfig(
        alias="bizrouter-test",
        model="synthetic/model",
        capabilities=caps,
        price_version="test",
        input_limit=32000,
        input_nanos=1000,
        output_nanos=2000,
        run_limit_nanos=100_000_000,
    )
    config = ProviderConfig(id="bizrouter", external=True, base_url=ENDPOINT, models=[cfg])
    replies = (
        [body(), research()] if staged else [json.loads((FIXTURE / "outline.json").read_text())]
    )
    if scenario == "bad-query":
        replies[1]["first"]["query"] = "sensitive text 999"
    if scenario == "v3.1":
        replies[1].pop("overview")
        replies[0]["sections"]["s2"]["author_question"] = "How were errors estimated"
    requests = []

    def respond(request):
        if request.method == "GET":
            assert str(request.url) == ENDPOINT + "/models"
            item = {
                "id": cfg.model,
                "context_length": cfg.input_limit,
                "max_output_tokens": 8192,
                "input_modalities": ["text"],
                "output_modalities": ["text"],
                "response_format_modes": ["json_schema"],
                "input_price_per_1m_usd": 1,
                "output_price_per_1m_usd": 2,
            }
            return httpx.Response(200, json={"data": [{"id": cfg.model}], "models": [item]})
        assert request.method == "POST" and str(request.url) == ENDPOINT + "/chat/completions"
        payload = json.loads(request.content)
        assert payload["model"] == cfg.model and payload["max_tokens"] == (4096 if staged else 8192)
        requests.append(request.method)
        if scenario == "lost-second" and len(requests) == 2:
            raise httpx.ReadTimeout("fake timeout")
        return httpx.Response(
            200,
            json={
                "model": cfg.model,
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(replies[len(requests) - 1])},
                    }
                ],
                "usage": {"prompt_tokens": 8, "completion_tokens": 4},
            },
        )

    # Exercise the backend's actual opt-in policy against a synthetic catalog.
    provider = HybridBizRouter(
        config,
        secrets.token_hex(16),  # Per-test placeholder for the mock transport.
        BizRouterPolicy(additional_capabilities=caps, allow=[cfg.model]),
        transport=httpx.MockTransport(respond),
    )
    (cfg,) = await provider.approved_models()
    assert caps == cfg.capabilities
    monkeypatch.setattr(live, "load_providers", lambda _: [provider])
    spec = bizrouter.suite({cfg.model: bizrouter.terms(cfg)}, Path.cwd())
    spec["staged"] = staged
    if scenario == "v3.1":
        spec["staged_version"] = "3.1"
    dest = tmp_path / version
    dest.mkdir()
    (dest / "suite.json").write_text(json.dumps(spec))
    for name, value in {
        "PO_BENCH_LIVE": "bizrouter",
        "PO_BENCH_MAX_NANOS": "100000000",
        "PO_BENCH_OUT": str(dest),
        "PO_BENCH_LANE": "m00",
        "PO_BENCH_REGISTRY": str(tmp_path),
        "PAPER_ORCHESTRA_REVISION": spec["worker"],
    }.items():
        monkeypatch.setenv(name, value)

    async def run():
        await live.test_outline_benchmark(
            "spectra", identities, keys, workspace, admin, worker_identity, caplog, monkeypatch
        )

    if scenario == "lost-second":
        with pytest.raises(pytest.fail.Exception, match="External dispatch failed"):
            await run()
        with pytest.raises(ValueError, match="unresolved"):
            bizrouter.spent(tmp_path)
    else:
        await run()
        assert bizrouter.spent(tmp_path) == 16000 * len(replies)
    assert len(requests) == len(replies)
    _, (record,) = load_results(dest, partial=True)
    html = render(spec, [record], summary([record]))
    if scenario == "v3.1":
        assert record["question_repairs"] == ["outline-body-1.sections.s2.author_question"]
        assert "v3.1" in html and "punctuation normalized" in html
    assert "Streaming off" in html
    assert bizrouter.usd(record["chargedNanos"]) in html
    assert record["suiteLimitNanos"] == record["remainingBeforeNanos"] == 100_000_000
    assert record["runLimitNanos"] == bizrouter.reservation(spec["rates"][cfg.model], version)
    if scenario == "lost-second":
        assert bizrouter.budget_usage(tmp_path, [record["run_id"]]) == (
            16000,
            32000 * 1000 + 4096 * 2000,
        )
        assert (
            record["chargedNanos"] == 16000
            and record["reservedNanos"] > 0
            and not record["published"]
        )
    elif scenario == "bad-query":
        assert record["outcome"] == "research_rejected"
        assert record["validation_field"] == "first.query"
        assert record["validation_rule"] == "unexpected_number"
        assert "sensitive text" not in json.dumps(record) + html
        assert "first.query" in html
    else:
        assert record["published"] and record["costNanos"] == 16000 * len(replies)
