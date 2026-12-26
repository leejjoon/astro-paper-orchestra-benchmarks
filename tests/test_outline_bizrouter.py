"""No network or SDK. Test the opt-in wrapper around the isolated gateway fixture."""

import argparse
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from adapters.scicollab import bizrouter as br
from adapters.scicollab import run
from benchmarks.outline.report import validate_call

RATE = {
    "model": "sample/test",
    "alias": "bizrouter-sample.test",
    "input_limit": 10000,
    "input_nanos": 1000,
    "output_nanos": 2000,
    "run_limit_nanos": 100_000_000,
    "price_version": "mock-v1",
    "stream": False,
    "reasoning_effort": None,
    "idle_timeout_seconds": 30,
    "total_timeout_seconds": 300,
}
RATES = {RATE["model"]: RATE}


class PaidTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        digest = patch.object(br, "worker_digest", return_value="synthetic-worker")
        digest.start()
        self.addCleanup(digest.stop)
        self.root = Path(temp.name)
        self.out = self.root / "paper_output" / "paired"

    def test_paid_mode_requires_consent_budget_and_complete_approval(self):
        base = ["bench", "--backend", ".", "--registry", ".", "--out", str(self.out)]
        with (
            patch.object(br, "preview", AsyncMock(return_value=(RATES, []))) as preview,
            patch.object(br, "execute") as execute,
            patch.object(sys, "path", list(sys.path)),
            patch.object(br.os, "umask"),
            redirect_stderr(io.StringIO()),
        ):
            with patch.object(sys, "argv", base + ["--max-usd", "5"]):
                br.main()
            execute.assert_not_called()
            with (
                patch.object(sys, "argv", base + ["--run-external"]),
                self.assertRaises(SystemExit),
            ):
                br.main()
            preview.return_value = RATES, [("v3", "sample/test")]
            with (
                patch.object(sys, "argv", base + ["--run-external", "--max-usd", "5"]),
                self.assertRaises(SystemExit),
            ):
                br.main()
            execute.assert_not_called()
            self.assertFalse(self.out.exists())

    def test_extended_requires_v31_before_discovery(self):
        base = ["bench", "--backend", ".", "--registry", ".", "--out", str(self.out), "--extended"]
        for launch, extra in [(br.main, []), (run.main, ["--provider", "test", "--all-served"])]:
            with (
                patch.object(sys, "argv", base + extra),
                redirect_stderr(io.StringIO()) as errors,
                self.assertRaises(SystemExit),
            ):
                launch()
            self.assertIn("--extended requires --staged-31", errors.getvalue())
        self.assertEqual(run.trials("none"), br.TRIALS)
        self.assertEqual(len(run.trials("none", extended=True)), 5)
        with patch.object(br, "revision", return_value="abc"):
            spec = br.suite(RATES, self.root, extended=True)
        self.assertTrue(spec["extended"])
        self.assertEqual(tuple(spec["inputs"]), run.trials("none", extended=True))

    def test_budget_precision_and_policy(self):
        for bad in ("0", "-1", "NaN", "inf", "2e3", "0.0000000001"):
            with self.assertRaises(argparse.ArgumentTypeError):
                br.usd_limit(bad)
        self.assertEqual(br.usd_limit("0.000000001"), 1)
        self.assertEqual(br.reservation(RATE, "v2"), 26_384_000)
        self.assertEqual(br.reservation(RATE, "v3"), 36_384_000)
        self.assertEqual(br.reservation({**RATE, "run_limit_nanos": 25_000_000}, "v3"), 25_000_000)
        with self.assertRaises(ValueError):
            br.reservation({**RATE, "run_limit_nanos": 10_000_000}, "v3")
        policy = br.policy(RATE, "v3", 36_384_000)
        self.assertEqual(
            policy,
            {
                "maxBudgetUsd": 0.036384,
                "llm": {
                    "model": RATE["alias"],
                    "externalProvider": "bizrouter",
                    "payer": "platform",
                },
            },
        )
        with self.assertRaises(ValueError):
            br.policy(RATE, "v3", 36_383_999)

    def test_alias_must_be_available_external_and_unchanged(self):
        option = {
            "external": True,
            "available": True,
            "provider": "bizrouter",
            "alias": RATE["alias"],
            "model": RATE["model"],
            "payers": ["platform"],
            "inputLimit": 10000,
            "inputNanos": 1000,
            "outputNanos": 2000,
            "priceVersion": "mock-v1",
            "maxBudgetUsd": 0.1,
        }
        self.assertTrue(br.authorized([option], RATE))
        for change in (
            {"available": None},
            {"external": False},
            {"priceVersion": "new"},
            {"outputNanos": 1},
            {"payers": ["personal"]},
            {"model": "other"},
        ):
            self.assertFalse(br.authorized([{**option, **change}], RATE))
        self.assertFalse(br.authorized([option, option], RATE))

    def test_both_versions_and_failed_charges_count(self):
        for version in br.VERSIONS:
            d = self.out / version / "m00" / "a"
            d.mkdir(parents=True)
            row = {
                "chargedNanos": 16000,
                "reservedNanos": 0,
                "state": "COMPLETED",
                "costNanos": 16000,
                "outcome": "body_rejected",
            }
            (d / "metrics.json").write_text(json.dumps(row))
        self.assertEqual(br.spent(self.out), 32000)
        for change in (
            {"outcome": "started"},
            {"reservedNanos": 10},
            {"state": "UNKNOWN"},
            {"chargedNanos": 0},
        ):
            (d / "metrics.json").write_text(json.dumps({**row, **change}))
            with self.assertRaises(ValueError):
                br.spent(self.out)

    def test_offline_recomputes_paid_cost_even_on_failure(self):
        data = {
            "request": "hash",
            "run_id": "test",
            "calls": 1,
            "model": RATE["model"],
            "chargedNanos": 16000,
            "state": "INVALID",
            "inputTokens": 8,
            "outputTokens": 4,
            "reservedNanos": 0,
            "costNanos": 16000,
            "outcome": "INVALID",
            "run_status": "FAILED",
        }
        spec = {"rates": RATES, "max_tokens": 8192, "provider": "bizrouter"}
        validate_call(data, spec, "mock", set())
        for change in ({"chargedNanos": 1}, {"costNanos": 0}, {"outputTokens": 5}):
            with self.assertRaises(ValueError):
                validate_call({**data, **change}, spec, "mock", set())

    def test_resume_refuses_new_prices_or_insufficient_remaining_budget(self):
        args = SimpleNamespace(out=self.out, max_usd=36_384_000, resume=False, backend=self.root)
        with (
            patch.object(br, "ROOT", self.root),
            patch.object(br, "revision", return_value="abc"),
            patch.object(br, "run_trials", return_value=1) as launch,
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(ValueError, "Stopped"):
                br.execute(args, RATES)
            launch.assert_called_once()
            args.resume = True
            with self.assertRaisesRegex(ValueError, "Prices"):
                br.execute(args, {RATE["model"]: {**RATE, "input_nanos": 999}})
            folder = self.out / "v2" / "m00" / "spectra"
            folder.mkdir(parents=True)
            (folder / "metrics.json").write_text(
                json.dumps(
                    {
                        "costNanos": 20_000_000,
                        "chargedNanos": 20_000_000,
                        "reservedNanos": 0,
                        "outcome": "published",
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "Need"):
                br.execute(args, RATES)
            launch.assert_called_once()

    def test_all_default_models_paired_with_no_duplicate_submissions(self):
        rates = {
            name: {**RATE, "model": name, "alias": "test-" + str(i)}
            for i, name in enumerate(br.MODELS)
        }
        args = SimpleNamespace(out=self.out, max_usd=2_000_000_000, resume=False, backend=self.root)

        def fake_trials(args, spec, lane, dest, mode, paid_lock):
            self.assertFalse(paid_lock.closed)
            staged = dest.name == "v3"
            model = spec["models"][lane]
            limit = 4096 if staged else 8192
            for trial in br.TRIALS:
                # Even a response that hits the length cap must be charged.
                request = "spectra" if trial == "repeat" else trial
                call = {
                    "state": "LENGTH",
                    "finishReason": "length",
                    "inputTokens": 1000,
                    "outputTokens": limit,
                    "costNanos": 1_000_000 + limit * 2000,
                    "reservedNanos": 0,
                    "durationMs": 700,
                    "firstOutputMs": 700,
                    "firstAnswerMs": 700,
                    "wire_effort": "default",
                    "request": request,
                    "max_tokens": limit,
                }
                row = {
                    **call,
                    "model": model,
                    "trial": trial,
                    "run_id": f"{dest.name}-{lane}-{trial}",
                    "utc": "2026-12-26",
                    "calls": 1,
                    "run_ms": 780,
                    "max_tokens": 8192,
                    "chargedNanos": call["costNanos"],
                    "outcome": "LENGTH",
                    "run_status": "FAILED",
                }
                if staged:
                    row["stages"] = [{**call, "callId": "outline-body-1"}]
                folder = dest / lane / trial
                folder.mkdir(parents=True)
                (folder / "metrics.json").write_text(json.dumps(row))
            return 0

        with (
            patch.object(br, "ROOT", self.root),
            patch.object(br, "revision", return_value="abc"),
            patch.object(br, "run_trials", side_effect=fake_trials) as launch,
            redirect_stdout(io.StringIO()),
        ):
            br.execute(args, rates)
            self.assertEqual(launch.call_count, 8)
            self.assertEqual(br.spent(self.out), 32 * (17_384_000 + 9_192_000))
            self.assertEqual(len((self.out / "v3" / "paired.csv").read_text().splitlines()), 33)
            self.assertIn("Gateway token charges", (self.out / "v2" / "report.html").read_text())
            args.resume = True
            br.execute(args, rates)
            self.assertEqual(launch.call_count, 8)

    def test_staged_31_uses_only_the_staged_reservation_and_freezes_revision(self):
        args = SimpleNamespace(
            out=self.out, max_usd=36_384_000, resume=False, backend=self.root, staged_31=True
        )
        with (
            patch.object(br, "ROOT", self.root),
            patch.object(br, "revision", return_value="abc"),
            patch.object(br, "run_trials", return_value=1) as launch,
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(ValueError, "Stopped"):
                br.execute(args, RATES)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[3], self.out / "v3")
            self.assertFalse((self.out / "v2").exists())
            path = self.out / "v3" / "suite.json"
            spec = json.loads(path.read_text())
            self.assertTrue(spec["staged"])
            self.assertEqual(spec.pop("staged_version"), "3.1")
            path.write_text(json.dumps(spec))
            args.resume = True
            with self.assertRaisesRegex(ValueError, "Prices"):
                br.execute(args, RATES)
            launch.assert_called_once()

    def test_resume_holds_only_an_explicit_verified_timeout(self):
        d = self.out / "v2" / "m00" / "repeat"
        d.mkdir(parents=True)
        spec = {
            "provider": "bizrouter",
            "max_tokens": 8192,
            "rates": RATES,
            "models": {"m00": RATE["model"]},
        }
        (self.out / "v2" / "suite.json").write_text(json.dumps(spec))
        data = {
            "request": "hash",
            "run_id": "run1",
            "model": RATE["model"],
            "trial": "repeat",
            "calls": 1,
            "inputTokens": None,
            "outputTokens": None,
            "reservedNanos": 26_384_000,
            "costNanos": None,
            "state": "UNKNOWN",
            "failure": "idle",
            "chargedNanos": 0,
            "run_status": "FAILED",
            "outcome": "UNKNOWN",
        }
        path = d / "metrics.json"
        path.write_text(json.dumps(data))
        for ids in ([], ["other"], ["run1", "extra"]):
            with self.assertRaises(ValueError):
                br.budget_usage(self.out, ids)
        self.assertEqual(br.budget_usage(self.out, ["run1"]), (0, 26_384_000))
        for change in (
            {"outcome": "started"},
            {"failure": "incomplete"},
            {"reservedNanos": 0},
            {"reservedNanos": 1},
            {"run_status": "RUNNING"},
        ):
            path.write_text(json.dumps({**data, **change}))
            with self.assertRaises(ValueError):
                br.spent(self.out, ["run1"])
