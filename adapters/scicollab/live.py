"""Opt-in connected trials, launched by run.py with a unique test workspace per trial."""

import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import aclosing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from integrations.scicollab.capabilities import outline
from integrations.scicollab.capabilities.staged_outline import (
    BODY_ID,
    RESEARCH_ID,
    STAGE_TOKENS,
)
from integrations.scicollab.outline_schema import valid_outline
from integrations.scicollab.tests.connected import (
    ManuscriptTransport,
    OutlineHost,
    clean_artifacts,
    download_artifact,
    upload,
    worker_identity,  # noqa: F401
)
from integrations.scicollab.worker import StagedOutline31Host, StagedOutlineHost
from methods.claims import valid_links
from methods.evidence import evidence_index
from methods.materials import inventory
from scicollab import model_stream
from scicollab.auth import USER, sign
from scicollab.model_gateway import Gateway
from scicollab.model_providers import ModelConfig, load_providers
from scicollab.temporal_worker import build_worker
from test_k3s_single_task import connected_api

from adapters.scicollab import bizrouter
from adapters.scicollab import control as extraction
from adapters.scicollab.control import ControlHost
from adapters.scicollab.run import BUDGETS, internal_provider, trials
from benchmarks.outline.cases import case_for


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def observe_effort(provider, info, cfg, monkeypatch):
    """Record only wire settings, HTTP status and aggregate usage, never stream text."""
    client = provider._client
    events = model_stream.events

    async def request(req):
        if req.method == "POST":
            payload = json.loads(req.content)
            assert payload.get("reasoning_effort") == cfg.reasoning_effort
            assert ("reasoning_effort" in payload) == (cfg.reasoning_effort is not None)
            info["wire_effort"] = payload.pop("reasoning_effort", "default")
            info["wire_request"] = digest(payload)

    async def response(resp):
        if resp.request.method == "POST":
            info["http_status"] = resp.status_code

    def observed_client(timeout):
        session = client(timeout)
        session.event_hooks["request"].append(request)
        session.event_hooks["response"].append(response)
        return session

    async def observed_events(*args):
        async for event in events(*args):
            if event != "[DONE]" and '"usage"' in event:
                usage = json.loads(event).get("usage") or {}
                details = usage.get("completion_tokens_details") or {}
                if isinstance(details, dict) and type(details.get("reasoning_tokens")) is int:
                    info["reasoning_tokens"] = details["reasoning_tokens"]
            yield event

    monkeypatch.setattr(provider, "_client", observed_client)
    monkeypatch.setattr(model_stream, "events", observed_events)


async def terminal(user, rid, refresh, timeout):
    # The fixture user credential expires at 300 s, just as the gateway's
    # total deadline elapses. Renew it before polling for a long run's result.
    renew_at = time.monotonic() + 150
    async with asyncio.timeout(timeout):
        while True:
            if time.monotonic() >= renew_at:
                user.headers["Authorization"] = "Bearer " + refresh()
                renew_at = time.monotonic() + 150
            run = (await user.get(f"/api/v1/runs/{rid}")).raise_for_status().json()["data"]
            if run["status"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
                return run
            await asyncio.sleep(0.25)


async def verify(user, blobs, rid, run, ids, base, info, folder):
    (bid,) = run["outputArtifacts"]
    raw, parents = await download_artifact(user, blobs, rid, bid)
    bundle = json.loads(raw)
    oid, cid = bundle["outlineId"], bundle["candidateId"]
    assert run["resultSummary"] == {"bundleArtifactId": bid, "candidateId": cid}
    assert parents == [ids[0], oid, cid] and bundle["inputArtifactIds"] == ids
    raw, parents = await download_artifact(user, blobs, rid, oid)
    plan = json.loads(raw)
    assert parents == ids and valid_outline(plan, bundle["evidence"])
    raw, parents = await download_artifact(user, blobs, rid, cid)
    assert parents == [ids[0], oid]
    assert json.loads(raw) == {**base, "parentSnapshotId": ids[0], "outline": oid}
    usage = bundle["usage"]
    assert usage["model"] == info["model"]
    assert (
        usage["costUsd"]
        == run["costAccounting"]["tokenCostUsd"]
        == info["costNanos"] / bizrouter.NANOS
    )
    for k in ("model", "inputTokens", "outputTokens"):
        assert run["costAccounting"][k] == usage[k] == info[k]
    assert bundle["implementationRevision"] == os.environ["PAPER_ORCHESTRA_REVISION"]
    assert bundle["maxTokens"] == info["max_tokens"]
    if "stages" in info:
        assert bundle["schemaVersion"] == 2 and len(info["stages"]) == 2
        for stage, call in zip(info["stages"], bundle["calls"], strict=True):
            assert stage["callId"] == call["callId"] and stage["max_tokens"] == call["maxTokens"]
            assert all(stage[k] == call["usage"][k] for k in ("inputTokens", "outputTokens"))
    save(folder / "outline.json", plan)
    save(folder / "manifest.json", bundle)
    info["outcome"] = "published"


@pytest.mark.parametrize(
    "trial", trials(os.getenv("PO_BENCH_CONTROL"), os.getenv("PO_BENCH_EXTENDED") == "1")
)
@pytest.mark.asyncio
async def test_outline_benchmark(
    trial,
    identities,
    keys,
    workspace,
    admin,
    worker_identity,  # noqa: F811
    caplog,
    monkeypatch,
):
    mode = os.getenv("PO_BENCH_LIVE")
    external = mode == "bizrouter"
    if mode not in ("internal-only", "bizrouter"):
        pytest.skip("Start with the isolated benchmark launcher.")
    caplog.set_level(logging.WARNING, logger="httpx")
    dest = Path(os.environ["PO_BENCH_OUT"])
    spec = json.loads((dest / "suite.json").read_text())
    if external != ("rates" in spec):
        pytest.fail("Wrong launcher for the selected suite.")
    if spec.get("extended"):
        assert spec.get("staged_version") == "3.1" and trial in spec["inputs"]
    lane = os.environ["PO_BENCH_LANE"]
    model = spec["models"][lane]
    folder = dest / lane / trial
    if folder.exists():
        pytest.skip("Never resubmit a started trial.")
    control = trial == "control"
    # Isolated pytest process. Restore the worker default after every trial.
    assert spec["max_tokens"] in BUDGETS
    staged = spec.get("staged", False)
    if not staged:
        monkeypatch.setattr(extraction if control else outline, "MAX_TOKENS", spec["max_tokens"])
    case = "spectra" if control else trial
    inputs = case_for(case).files()
    assert inputs == spec["inputs"][case]
    index = evidence_index(
        inventory(
            idea=inputs["idea.md"],
            experimental_log=inputs["experimental_log.md"],
            user_figures=json.loads(inputs["figures_info.json"]),
        )
    )
    host_type = StagedOutlineHost if staged else ControlHost if control else OutlineHost
    if "staged_version" in spec:
        assert staged and spec["staged_version"] == "3.1"
        host_type = StagedOutline31Host
    cap = host_type.capability.meta.id
    providers = load_providers(Path(os.environ["PO_BENCH_REGISTRY"]))
    if external:
        version = "v3" if staged else "v2"
        if (
            control
            or spec["provider"] != "bizrouter"
            or cap != bizrouter.capability(version)
            or spec["max_tokens"] != 8192
        ):
            pytest.fail("Only paired synthetic outline runs are authorized.")
        provider = bizrouter.provider_for(providers)
        rate = spec["rates"][model]
        selected = [
            c
            for c in await provider.approved_models()
            if c.model == model and cap in c.capabilities
        ]
        if len(selected) != 1 or bizrouter.terms(selected[0]) != rate:
            pytest.fail("Model approval, settings or pricing changed.")
        cfg = selected[0]
    else:
        provider = internal_provider(providers, spec["provider"])
        cfg = ModelConfig(
            alias="benchmark",
            model=model,
            capabilities={cap},
            input_limit=131072,
            input_nanos=0,
            output_nanos=0,
            price_version="internal-benchmark",
            run_limit_nanos=1,
            stream=spec["stream"],
            reasoning_effort=spec["effort"][model],
            idle_timeout_seconds=spec["idle_s"],
            total_timeout_seconds=spec["total_s"],
        )
        provider.config = provider.config.model_copy(update={"models": (cfg,)})
        providers = [provider]
    info = {
        "model": model,
        "max_tokens": spec["max_tokens"],
        "trial": trial,
        "utc": datetime.now(UTC).isoformat(),
        "calls": 0,
        "outcome": "started",
    }
    path = folder / "metrics.json"
    # Observe the actual worker decision, without retaining rejected replies.
    execute = outline.Outline.execute

    async def observe_validation(self, ctx):
        try:
            return await execute(self, ctx)
        except outline.OutlineValidation as error:
            info["validation_field"], info["validation_rule"] = error.details
            raise

    monkeypatch.setattr(outline.Outline, "execute", observe_validation)
    send = provider.send
    current = {} if staged else info
    observe_effort(provider, current, cfg, monkeypatch)
    if staged:
        info["stages"] = []

    async def instrument(config, body, attempt):
        if config != cfg:
            raise ValueError("Unexpected model or rate change before dispatch.")
        payload = body.model_dump(exclude={"runId"})
        if staged:
            assert (
                body.callId == (BODY_ID, RESEARCH_ID)[info["calls"]]
                and body.maxTokens == STAGE_TOKENS
            )
            current.clear()
            current.update(callId=body.callId, max_tokens=body.maxTokens, request=digest(payload))
            info["calls"] += 1
            # The body request is always made, including runs that stop before research.
            info.setdefault("request", current["request"])
        else:
            assert info["calls"] == 0 and body.maxTokens == spec["max_tokens"]
            info.update(
                calls=1,
                request=digest(payload),
                baseline_request=digest({**payload, "maxTokens": BUDGETS[0]}),
            )
        save(path, info)
        observe = attempt.observe

        def count(delta, reason):
            if delta.get("reasoning") or delta.get("reasoning_content"):
                current["reasoning_seen"] = True
            observe(delta, reason)

        current["reasoning_seen"] = False
        attempt.observe = count
        try:
            state, result = await send(config, body, attempt)
        finally:
            if staged:
                info["stages"].append(current.copy())
                save(path, info)
        if state == "COMPLETED" and not control and not staged:
            info["structure"] = valid_outline(result["json"])
            info["claims_aligned"] = valid_links(result["json"])
            info["links_known"] = valid_links(result["json"], index)
        return state, result

    provider.send = instrument
    auth, owner, _, _ = identities
    auth = replace(auth, workers_dir=worker_identity)
    auth.policy.grants = {"alice": {workspace: "OWNER"}}
    headers = {"Authorization": "Bearer " + owner, "X-Workspace-ID": workspace}
    ws = f"/api/v1/workspaces/{workspace}"
    gateway = Gateway(providers, Fernet.generate_key())
    async with (
        connected_api(auth, workspace, gateway) as (services, url),
        httpx.AsyncClient(base_url=url, headers=headers, trust_env=False) as user,
        httpx.AsyncClient(trust_env=False) as blobs,
        aclosing(ManuscriptTransport(url)) as transport,
    ):
        host = host_type(transport, os.environ["PAPER_ORCHESTRA_REVISION"], workspace)
        assignment = {"workerId": "paper", "taskQueue": workspace, "minimumRole": "EDITOR"}
        (
            await user.put("/api/v1/admin/capabilities/" + cap, headers=admin, json=assignment)
        ).raise_for_status()
        await host.register_all_manifests()
        setting = ws + "/capabilities/" + cap
        (await user.put(setting)).raise_for_status()
        auth.policy.grants["alice"][workspace] = "EDITOR"
        options = (
            (await user.get(setting + "/models", timeout=15)).raise_for_status().json()["data"]
        )
        if external:
            if not bizrouter.authorized(options, rate):
                pytest.fail("External alias is no longer available at the approved rate.")
            try:
                limit = int(os.environ["PO_BENCH_MAX_NANOS"])
                hold_ids = json.loads(os.environ.get("PO_BENCH_HOLD_IDS", "[]"))
                remaining = limit - bizrouter.spent(dest.parent, hold_ids)
                info.update(
                    suiteLimitNanos=limit,
                    remainingBeforeNanos=remaining,
                    runLimitNanos=bizrouter.reservation(rate, version),
                )
                policy = bizrouter.policy(rate, version, remaining)
            except ValueError as exc:
                print("BUDGET", exc, flush=True)
                raise
        else:
            (option,) = options
            assert option["available"] and not option["external"]
            policy = {"maxBudgetUsd": 0, "llm": {"model": cfg.alias, "payer": "platform"}}
        try:
            files = {
                "idea": "idea.md",
                "experimentalLog": "experimental_log.md",
                "template": "template.tex",
                "guidelines": "guidelines.md",
                "figuresInfo": "figures_info.json",
            }
            refs = {
                k: await upload(user, blobs, ws, f, inputs[f].encode()) for k, f in files.items()
            }
            base = {
                "schemaVersion": 2,
                "manuscriptId": "pilot",
                "parentSnapshotId": None,
                "materials": refs,
            }
            sid = await upload(user, blobs, ws, "snapshot.json", json.dumps(base).encode())
            ids = [sid, *refs.values()]
            request = {
                "capabilityId": cap,
                "inputs": {"snapshotId": sid, "researchCutoff": "2026-10"},
                "contextRefs": {"artifactIds": ids},
                "policy": policy,
            }
            folder.mkdir(parents=True, exist_ok=False)
            info["submission"] = uuid4().hex
            save(path, info)
            start = time.monotonic()
            resp = await user.post(
                ws + "/runs", headers={"Idempotency-Key": info["submission"]}, json=request
            )
            rid = info["run_id"] = resp.raise_for_status().json()["data"]["runId"]
            save(path, info)
            async with build_worker(services.temporal, host, transport):
                run = await terminal(
                    user,
                    rid,
                    lambda: sign(keys[0], USER, auth.policy.issuer, "alice"),
                    cfg.total_timeout_seconds * (2 if staged else 1) + (90 if staged else 65),
                )
                info.update(
                    run_status=run["status"], run_ms=round(1000 * (time.monotonic() - start))
                )
            async with services.records(workspace, "", False) as db:
                calls = {c["callId"]: c for c in await db.values("llm_calls")}
                stages = info["stages"] if staged else [info]
                assert len(calls) == info["calls"] == len(stages) > 0
                for stage in stages:
                    call = calls[stage["callId"]] if staged else next(iter(calls.values()))
                    assert call["runId"] == rid
                    for key in (
                        "state",
                        "firstOutputMs",
                        "firstAnswerMs",
                        "durationMs",
                        "finishReason",
                        "failure",
                        "inputTokens",
                        "outputTokens",
                        "costNanos",
                        "reservedNanos",
                    ):
                        stage[key] = call.get(key)
                if staged:
                    assert all(s["state"] == "COMPLETED" for s in stages[:-1])
                    for key in ("state", "failure", "finishReason"):
                        info[key] = stages[-1][key]
                    for key in ("firstOutputMs", "firstAnswerMs"):
                        info[key] = stages[0][key]
                    for key in (
                        "durationMs",
                        "inputTokens",
                        "outputTokens",
                        "costNanos",
                        "reservedNanos",
                        "reasoning_tokens",
                    ):
                        values = [s.get(key) for s in stages]
                        info[key] = None if None in values else sum(values)
                    info["reasoning_seen"] = any(s["reasoning_seen"] for s in stages)
                if external:
                    info["chargedNanos"] = sum(c.get("costNanos", 0) for c in calls.values())
                    accounting = run["costAccounting"]
                    assert (
                        accounting["provider"] == "bizrouter" and accounting["alias"] == cfg.alias
                    )
                    assert accounting["tokenCostUsd"] == info["chargedNanos"] / bizrouter.NANOS
                    assert accounting["reservedUsd"] == info["reservedNanos"] / bizrouter.NANOS
                    assert info["chargedNanos"] + info["reservedNanos"] <= bizrouter.reservation(
                        rate, version
                    )
                save(path, info)
                assert not await db.values("llm_responses")
            if run["status"] == "SUCCEEDED":
                assert info["state"] == "COMPLETED" and info["reservedNanos"] == 0
                assert info["costNanos"] == info.get("chargedNanos", 0)
                if control:
                    (aid,) = run["outputArtifacts"]
                    raw, parents = await download_artifact(user, blobs, rid, aid)
                    assert parents == ids and run["resultSummary"] == {"bundleArtifactId": aid}
                    save(folder / "extraction.json", json.loads(raw))
                    info["outcome"] = "extracted"
                else:
                    await verify(user, blobs, rid, run, ids, base, info, folder)
            else:
                assert run["status"] == "FAILED" and not run["outputArtifacts"]
                info["outcome"] = info["state"]
                if info["state"] == "COMPLETED" and not control:
                    if staged:
                        info["outcome"] = (
                            "body_rejected" if len(stages) == 1 else "research_rejected"
                        )
                    else:
                        info["outcome"] = (
                            "link_rejected" if info["structure"] else "structure_rejected"
                        )
            save(path, info)
            print("TRIAL", model, trial, info["outcome"], info.get("durationMs"), flush=True)
            if external and info["state"] in {"UNKNOWN", "REJECTED", "UNSENT"}:
                pytest.fail("External dispatch failed. Check the run before continuing.")
        finally:
            await clean_artifacts(services, workspace)
