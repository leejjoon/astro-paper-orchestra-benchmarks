"""Run an explicit internal benchmark with a frozen model list and isolated K3s fixtures."""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchmarks.outline.cases import TRIALS, case_for, suite_trials
from benchmarks.outline.protocol import (
    BUDGETS,
    EFFORTS,
    ROOT,
    admitted,
    compatible,
    effort_spec,
    trials,
)


def application_root():
    value = os.environ.get("PAPER_ORCHESTRA_ROOT")
    if not value:
        raise ValueError("Set PAPER_ORCHESTRA_ROOT to the application checkout for live runs.")
    root = Path(value).expanduser().resolve()
    for file in ("integrations/scicollab/worker.py", "methods/evidence.py", "methods/materials.py"):
        if not (root / file).is_file():
            raise ValueError(f"Missing application file {file} under PAPER_ORCHESTRA_ROOT")
    return root


def revision(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()


def worker_digest():
    application = application_root()
    files = sorted(
        p
        for pat in (
            "integrations/scicollab/*.py",
            "integrations/scicollab/capabilities/*.py",
            "methods/claims.py",
            "methods/evidence.py",
            "methods/materials.py",
            "methods/outline*.py",
            "methods/prompts/*outline*.py",
            "utils/factcheck.py",
            "utils/prompt_utils.py",
        )
        for p in application.glob(pat)
    )
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()


def internal_provider(providers, provider_id):
    matches = [p for p in providers if p.config.id == provider_id]
    if len(matches) != 1 or matches[0].config.external:
        raise SystemExit("Select a single internal provider.")
    provider = matches[0]
    if any(m.input_nanos or m.output_nanos for m in provider.config.models):
        raise SystemExit("Use a dedicated internal, zero-price registry.")
    return provider


async def discover(args):
    from scicollab.model_providers import load_providers

    provider = internal_provider(load_providers(args.registry), args.provider)
    served = await provider.discover()
    if not served:
        raise SystemExit("No models discovered. No inference attempted.")
    configured = {m.model: m.reasoning_effort for m in provider.config.models}
    selected = sorted(served) if args.all_served else args.models
    if not set(selected) <= served or len(set(selected)) != len(selected):
        raise SystemExit("Select distinct served models.")
    return {
        "provider": args.provider,
        "served": sorted(served),
        "models": {f"m{i:02d}": m for i, m in enumerate(selected)},
        "effort": {m: configured.get(m) for m in selected},
        "configured": sorted(configured),
    }


def run_trials(args, spec, name, dest, mode, *, paid_lock=None):
    """Launch one model in an isolated process. Only print sanitized progress."""
    external = paid_lock is not None
    env = dict(
        os.environ,
        SCICOLLAB_TEST_K3S="1",
        PO_BENCH_LIVE="bizrouter" if external else "internal-only",
        PO_BENCH_CONTROL=mode,
        PO_BENCH_EXTENDED="1" if spec.get("extended") else "0",
        PO_BENCH_OUT=str(dest),
        PO_BENCH_LANE=name,
        PO_BENCH_REGISTRY=str(args.registry),
        PAPER_ORCHESTRA_REVISION=spec["worker"],
        PYTHONPATH=os.pathsep.join(
            [str(application_root()), str(args.backend / "tests"), str(args.backend / "src")]
        ),
    )
    env.pop("SCICOLLAB_TEST_PROVIDER_DIR", None)
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "-p",
        "conftest",
        "-p",
        "test_k3s_single_task",
        "--asyncio-mode=auto",
        "-o",
        "asyncio_default_fixture_loop_scope=function",
        "--capture=tee-sys",
        "--tb=short",
        "--show-capture=no",
        "adapters/scicollab/live.py",
    ]
    if external:
        env["PO_BENCH_MAX_NANOS"] = str(args.max_usd)
        env["PO_BENCH_HOLD_IDS"] = json.dumps(args.hold_timeout)
        env.pop("PYTEST_ADDOPTS", None)
        cmd.append("-x")
    with subprocess.Popen(
        cmd,
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        # Keep the suite locked if the launcher exits before its paid subprocess.
        pass_fds=(paid_lock.fileno(),) if external else (),
    ) as proc:
        for line in proc.stdout:
            if line.lstrip(".s").startswith("TRIAL ") or line.startswith(
                ("FAILED ", "ERROR ", "BUDGET ")
            ):
                print(name, line.strip()[:240], flush=True)
        if proc.wait():
            return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--out", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--all-served", action="store_true")
    selection.add_argument("--models", nargs="+")
    parser.add_argument("--jobs", type=int, default=1, choices=range(1, 9))
    parser.add_argument("--max-tokens", type=int, choices=BUDGETS, default=BUDGETS[0])
    parser.add_argument(
        "--efforts", nargs="+", choices=EFFORTS, help="Compare explicit efforts at 8192 tokens"
    )
    parser.add_argument(
        "--probe-only", action="store_true", help="Only run extraction controls for --efforts"
    )
    staged = parser.add_mutually_exclusive_group()
    staged.add_argument("--staged-31", action="store_true", help="Benchmark only staged v3.1")
    staged.add_argument(
        "--staged", action="store_true", help="Benchmark outline v3 with two 4096-token stages"
    )
    parser.add_argument(
        "--model-effort",
        action="append",
        nargs=2,
        metavar=("MODEL", "EFFORT"),
        default=[],
        help="Override a model's registry effort for a single suite",
    )
    parser.add_argument(
        "--after", type=Path, help="Wait for each model in a matching lower-budget run"
    )
    parser.add_argument(
        "--run-internal",
        action="store_true",
        help="Authorize inference on the chosen zero-price internal models",
    )
    parser.add_argument(
        "--resume", action="store_true", help="Run only trials with no submission directory"
    )
    controls = parser.add_mutually_exclusive_group()
    controls.add_argument(
        "--control",
        action="store_true",
        help="Run one extraction control per model on an existing suite",
    )
    controls.add_argument(
        "--with-control", action="store_true", help="Append extraction to each model's trials"
    )
    parser.add_argument(
        "--wait-seconds",
        type=int,
        default=0,
        help="How long to wait for each model's prerequisite trials",
    )
    parser.add_argument(
        "--extended", action="store_true", help="Use longer astronomy cases with --staged-31"
    )
    args = parser.parse_args()
    if args.extended and not args.staged_31:
        parser.error("--extended requires --staged-31.")
    os.umask(0o077)
    args.backend = args.backend.resolve()
    args.registry = args.registry.resolve()
    dest = args.out.resolve()
    if ROOT / "paper_output" not in dest.parents:
        parser.error("Store private run files under paper_output/")
    wait_probes = args.efforts and args.resume and not args.probe_only
    if args.wait_seconds < 0 or (
        args.wait_seconds and not (args.control or args.after or wait_probes)
    ):
        parser.error("Use --wait-seconds with --control, --after or a resumed effort sweep.")
    if args.control and args.after:
        parser.error("Use --with-control or run --control separately on the current suite.")
    if args.probe_only and not args.efforts:
        parser.error("--probe-only requires --efforts")
    if args.efforts and (
        args.after
        or args.control
        or args.with_control
        or args.max_tokens != BUDGETS[0]
        or len(set(args.efforts)) != len(args.efforts)
    ):
        parser.error("Select distinct efforts at 8192 tokens. Each effort includes a control.")
    if (args.staged or args.staged_31) and (
        args.control
        or args.with_control
        or args.after
        or args.efforts
        or args.max_tokens != BUDGETS[0]
    ):
        parser.error("Staged outlines require a standalone suite at 8192 tokens.")
    if args.model_effort and (
        args.efforts or len(dict(args.model_effort)) != len(args.model_effort)
    ):
        parser.error("Use a single effort per model outside --efforts.")
    sys.path.insert(0, str(args.backend / "src"))
    spec = asyncio.run(discover(args))
    for model, effort in args.model_effort:
        if model not in spec["effort"] or effort not in EFFORTS:
            parser.error("Use a selected model and a recognized reasoning effort.")
        spec["effort"][model] = None if effort == "default" else effort
    if args.staged or args.staged_31:
        spec["staged"] = True
    if args.staged_31:
        spec["staged_version"] = "3.1"
    if args.extended:
        spec["extended"] = True
    spec.update(
        backend=revision(args.backend),
        worker=worker_digest(),
        inputs={t: case_for(t).files() for t in suite_trials(args.extended)},
        stream=True,
        idle_s=30,
        total_s=300,
        max_tokens=args.max_tokens,
        jobs=args.jobs,
    )
    mode = "only" if args.control else "include" if args.with_control else "none"
    count = (
        len(args.efforts) * (1 if args.probe_only else 1 + len(TRIALS))
        if args.efforts
        else len(trials(mode, args.extended))
    )
    print(
        "Planned",
        len(spec["models"]) * count,
        "trials at",
        args.max_tokens,
        spec["models"],
        flush=True,
    )
    if args.after and not compatible(json.loads((args.after / "suite.json").read_text()), spec):
        parser.error("Only the output budget may change from the previous suite.")
    if not args.run_internal:
        return
    if args.efforts and not args.resume:
        dest.mkdir(parents=True, exist_ok=False)
    for level in args.efforts or [None]:
        path = (dest / level if level else dest) / "suite.json"
        target = effort_spec(spec, level) if level else spec
        if args.resume or args.control:
            if json.loads(path.read_text()) != target:
                parser.error("Registry, code, settings or fixtures differ from the saved run.")
        else:
            path.parent.mkdir(parents=True, exist_ok=False)
            path.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n")

    def launch(name, dest, mode):
        if args.control or args.after:
            deadline = time.monotonic() + args.wait_seconds
            for trial in TRIALS if args.control else trials(mode, args.extended):
                metrics = (args.after or dest) / name / trial / "metrics.json"
                while (
                    not metrics.exists() or json.loads(metrics.read_text())["outcome"] == "started"
                ):
                    if time.monotonic() >= deadline:
                        print("Incomplete full trials for", name, flush=True)
                        return 1
                    time.sleep(5)
        if revision(args.backend) != spec["backend"] or worker_digest() != spec["worker"]:
            print("Code changed before running", name, flush=True)
            return 1
        if run_trials(args, spec, name, dest, mode):
            return 1
        for trial in trials(mode, args.extended):
            metrics = dest / name / trial / "metrics.json"
            if not metrics.exists() or json.loads(metrics.read_text())["outcome"] == "started":
                print("Unresolved submission", name, trial, flush=True)
                return 1
        return 0

    def lane(name):
        if not args.efforts:
            return launch(name, dest, mode)
        if args.wait_seconds:
            deadline = time.monotonic() + args.wait_seconds
            for effort in EFFORTS:
                if not (dest / effort / "suite.json").exists():
                    continue
                path = dest / effort / name / "control" / "metrics.json"
                while not path.exists() or json.loads(path.read_text())["outcome"] == "started":
                    if time.monotonic() >= deadline:
                        print("Incomplete controls for", name, flush=True)
                        return 1
                    time.sleep(3)
        # One active call per model. Rotate the order to spread load over settings.
        offset = int(name[1:]) % len(args.efforts)
        for level in args.efforts[offset:] + args.efforts[:offset]:
            folder = dest / level
            probe = folder / name / "control" / "metrics.json"
            if not probe.exists() and launch(name, folder, "only"):
                return 1
            record = json.loads(probe.read_text())
            if record["outcome"] == "started":
                return 1
            print(name, level, "control", record.get("http_status"), record["outcome"], flush=True)
            if not args.probe_only and admitted(record) and launch(name, folder, "none"):
                return 1
        return 0

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lane, spec["models"]))
    if any(results):
        raise SystemExit(
            "Check incomplete trials before resuming. Existing submissions will be skipped."
        )


if __name__ == "__main__":
    main()
