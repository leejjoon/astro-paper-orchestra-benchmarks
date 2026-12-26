"""Preview or explicitly authorize paired v2 and v3 synthetic trials on BizRouter."""

import argparse
import asyncio
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path

from benchmarks.outline.cases import TRIALS, case_for, suite_trials
from benchmarks.outline.protocol import NANOS, ROOT, usd

from .run import revision, run_trials, worker_digest

MODELS = (
    "google/gemini-helium",
    "openai/gpt-6.1-terra",
    "anthropic/claude-sonnet-5.6",
    "upstage/solar-pro4",
)
VERSIONS = ("v2", "v3")


def usd_limit(value):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9})?", value) or Decimal(value) <= 0:
        raise argparse.ArgumentTypeError(
            "Use a positive USD amount with up to nine decimal places."
        )
    return int(Decimal(value) * NANOS)


def capability(version):
    return "sci.paper-orchestra.outline@" + version


def provider_for(providers):
    from scicollab.bizrouter import HybridBizRouter

    matches = [p for p in providers if isinstance(p, HybridBizRouter)]
    if len(matches) != 1:
        raise ValueError("A backend-managed hybrid BizRouter registry is required.")
    return matches[0]


def terms(cfg):
    return {
        k: getattr(cfg, k)
        for k in (
            "alias",
            "model",
            "input_limit",
            "input_nanos",
            "output_nanos",
            "price_version",
            "run_limit_nanos",
            "stream",
            "reasoning_effort",
            "idle_timeout_seconds",
            "total_timeout_seconds",
        )
    }


def reservation(rate, version):
    # Gateway holds the full input ceiling on each call. V3 settles between calls.
    n = 2 if version == "v3" else 1
    per_call = rate["input_limit"] * rate["input_nanos"] + (8192 // n) * rate["output_nanos"]
    if per_call > rate["run_limit_nanos"]:
        raise ValueError("Gateway reservation exceeds model limit for " + rate["model"])
    return min(per_call * n, rate["run_limit_nanos"])


def authorized(options, rate):
    matches = [o for o in options if o["provider"] == "bizrouter" and o["alias"] == rate["alias"]]
    if len(matches) != 1:
        return False
    option = matches[0]
    return (
        option["available"] is True
        and option["external"] is True
        and "platform" in option["payers"]
        and option["model"] == rate["model"]
        and option["priceVersion"] == rate["price_version"]
        and option["inputLimit"] == rate["input_limit"]
        and option["inputNanos"] == rate["input_nanos"]
        and option["outputNanos"] == rate["output_nanos"]
        and option["maxBudgetUsd"] == rate["run_limit_nanos"] / NANOS
    )


def versions(args):
    return ("v3",) if getattr(args, "staged_31", False) else VERSIONS


async def preview(args):
    from cryptography.fernet import Fernet
    from scicollab.model_gateway import Gateway
    from scicollab.model_providers import load_providers

    providers = load_providers(args.registry)
    provider = provider_for(providers)
    gateway = Gateway(providers, Fernet.generate_key())
    configs = {m.model: m for m in await provider.approved_models()}
    rates = {}
    blocked = []
    print("Synthetic outlines via BizRouter · platform payer · USD")
    for model in args.models:
        if model not in configs:
            raise ValueError(f"{model} unavailable under the current BizRouter policy.")
        rates[model] = terms(configs[model])
        if min(rates[model]["input_nanos"], rates[model]["output_nanos"]) <= 0:
            raise ValueError("Expected positive catalog prices for both input and output.")
    for version in versions(args):
        options = await gateway.catalog(capability(version))
        for model, rate in rates.items():
            ok = authorized(options, rate)
            if not ok:
                blocked.append((version, model))
            print(
                version,
                model,
                "approved" if ok else "BLOCKED",
                rate["alias"],
                "effort",
                rate["reasoning_effort"] or "default",
                "stream",
                rate["stream"],
                "input/output per 1M",
                usd(rate["input_nanos"] * 10**6),
                usd(rate["output_nanos"] * 10**6),
                "run budget",
                usd(reservation(rate, version)),
            )
    count = len(suite_trials(True) if getattr(args, "extended", False) else TRIALS)
    budgets = [reservation(r, v) for v in versions(args) for r in rates.values()]
    calls = sum(2 if v == "v3" else 1 for v in versions(args))
    print(len(budgets) * count, "trials,", calls * len(rates) * count, "maximum calls")
    print(
        "Largest run budget", usd(max(budgets)), "· sum of run budgets", usd(sum(budgets) * count)
    )
    print(
        "Illustrative total for 2,000 input and 1,000 output tokens per call",
        usd(
            sum(2000 * r["input_nanos"] + 1000 * r["output_nanos"] for r in rates.values())
            * calls
            * count
        ),
    )
    if blocked:
        print(
            len(blocked),
            "model/version selections blocked. Check backend authorization before running.",
        )
    return rates, blocked


def suite(rates, backend, *, extended=False):
    spec = {
        "provider": "bizrouter",
        "rates": rates,
        "backend": revision(backend),
        "worker": worker_digest(),
        "models": {f"m{i:02d}": m for i, m in enumerate(rates)},
        "effort": {m: r["reasoning_effort"] for m, r in rates.items()},
        "inputs": {t: case_for(t).files() for t in suite_trials(extended)},
        "max_tokens": 8192,
        "jobs": 1,
    }
    if extended:
        spec["extended"] = True
    for key, field in (
        ("stream", "stream"),
        ("idle_s", "idle_timeout_seconds"),
        ("total_s", "total_timeout_seconds"),
    ):
        values = {r[field] for r in rates.values()}
        spec[key] = values.pop() if len(values) == 1 else None
    return spec


def budget_usage(root, hold_ids=()):
    """Count settled charges and keep the entire reservation for reviewed terminal timeouts."""
    total = held = 0
    pending = set(hold_ids)
    for folder in root.glob("v[23]/m*/*"):
        if not folder.is_dir():
            continue
        path = folder / "metrics.json"
        data = json.loads(path.read_text()) if path.exists() else {}
        charge = data.get("chargedNanos")
        if data.get("state") == "UNKNOWN" and data.get("run_id") in pending:
            from benchmarks.outline.report import validate_call

            spec = json.loads((folder.parents[1] / "suite.json").read_text())
            model = spec["models"][folder.parent.name]
            if (
                data.get("run_status") != "FAILED"
                or data.get("outcome") != "UNKNOWN"
                or data.get("failure") not in {"idle", "deadline"}
                or data["model"] != model
                or data.get("trial") != folder.name
                or folder.name not in suite_trials(spec.get("extended", False))
                or not spec.get("rates")
                or type(charge) is not int
                or charge < 0
            ):
                raise ValueError(f"Only recorded terminal timeouts can be held: {folder}")
            validate_call(data, spec, path, set())
            reserved = data["reservedNanos"]
            if (
                not 0
                < reserved
                <= reservation(spec["rates"][model], folder.parents[1].name) - charge
            ):
                raise ValueError(f"Invalid reservation: {folder}")
            pending.remove(data["run_id"])
            held += reserved
            total += charge
            continue
        if (
            data.get("outcome", "started") == "started"
            or data.get("reservedNanos") != 0
            or type(charge) is not int
            or charge < 0
            or charge != sum(c.get("costNanos") or 0 for c in data.get("stages", [data]))
            or data.get("state") == "UNKNOWN"
        ):
            raise ValueError(f"Reconcile unresolved submission before continuing: {folder}")
        total += charge
    if pending:
        raise ValueError("No matching terminal timeout for a requested hold.")
    return total, held


def spent(root, hold_ids=()):
    return sum(budget_usage(root, hold_ids))


def policy(rate, version, remaining):
    ceiling = reservation(rate, version)
    if ceiling > remaining:
        raise ValueError(f"Need {usd(ceiling)} for the next run, {usd(remaining)} left.")
    return {
        "maxBudgetUsd": ceiling / NANOS,
        "llm": {"model": rate["alias"], "payer": "platform", "externalProvider": "bizrouter"},
    }


def execute(args, rates):
    import fcntl

    from benchmarks.outline.report import build
    from benchmarks.outline.staged import compare

    root = args.out.resolve()
    if ROOT / "paper_output" not in root.parents:
        raise ValueError("Store private results under paper_output/.")
    spec = suite(rates, args.backend, extended=getattr(args, "extended", False))
    if getattr(args, "staged_31", False):
        spec["staged_version"] = "3.1"
    if (
        not args.resume
        and max(reservation(r, v) for r in rates.values() for v in versions(args)) > args.max_usd
    ):
        raise ValueError("The limit is below the largest single run budget. No trials started.")
    if not args.resume:
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for version in versions(args):
            target = root / version / "suite.json"
            expected = {**spec, "staged": version == "v3"}
            if args.resume:
                if json.loads(target.read_text()) != expected:
                    raise ValueError(
                        "Prices, models, code, inputs or settings changed. Stop to review."
                    )
            else:
                target.parent.mkdir()
                target.write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n")
        for lane, model in spec["models"].items():
            for version in versions(args):
                dest = root / version
                if revision(args.backend) != spec["backend"] or worker_digest() != spec["worker"]:
                    raise ValueError("Code changed during the benchmark.")
                remaining = args.max_usd - spent(root, getattr(args, "hold_timeout", ()))
                if all((dest / lane / trial).exists() for trial in spec["inputs"]):
                    continue
                policy(rates[model], version, remaining)
                print(version, model, "remaining", usd(remaining), flush=True)
                if run_trials(args, spec, lane, dest, "none", paid_lock=lock):
                    raise ValueError(
                        "Stopped. Check the saved run status and charges before resuming."
                    )
                if not all((dest / lane / t / "metrics.json").exists() for t in spec["inputs"]):
                    raise ValueError("Incomplete trial group.")
        charged, held = budget_usage(root, getattr(args, "hold_timeout", ()))
        print("Gateway token charges", usd(charged), "outstanding", usd(held))
        for version in versions(args):
            build(root / version)
        if "v2" in versions(args):
            compare(root / "v2", root / "v3")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--run-external",
        action="store_true",
        help="Consent to sending synthetic inputs to paid BizRouter models",
    )
    parser.add_argument(
        "--max-usd",
        type=usd_limit,
        help="Aggregate gateway token budget for both suites, including prior trials",
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--staged-31", action="store_true", help="Run only v3.1 on the v3 capability"
    )
    parser.add_argument(
        "--hold-timeout",
        action="append",
        default=[],
        metavar="RUN_ID",
        help="On resume, keep a failed timeout's full reservation and skip that submission",
    )
    parser.add_argument(
        "--extended", action="store_true", help="Use longer astronomy cases with --staged-31"
    )
    args = parser.parse_args()
    if args.extended and not args.staged_31:
        parser.error("--extended requires --staged-31.")
    if args.hold_timeout and not args.resume:
        parser.error("--hold-timeout requires --resume.")
    if len(set(args.models)) != len(args.models):
        parser.error("Choose distinct model IDs.")
    if args.run_external and not (args.out and args.max_usd):
        parser.error("Paid trials require --out and --max-usd.")
    if args.resume and not args.run_external:
        parser.error("Use --resume with --run-external.")
    os.umask(0o077)
    args.backend = args.backend.resolve()
    args.registry = args.registry.resolve()
    sys.path.insert(0, str(args.backend / "src"))
    try:
        rates, blocked = asyncio.run(preview(args))
        if args.run_external:
            if blocked:
                parser.error(
                    "No inference attempted. All requested models must be approved for both workers."
                )
            execute(args, rates)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
