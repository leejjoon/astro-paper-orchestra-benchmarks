"""Shared experiment settings and accounting for replaying recorded suites."""

from decimal import Decimal
from pathlib import Path

from .cases import TRIALS, suite_trials

NANOS = 1_000_000_000


def usd(nanos):
    return f"${Decimal(nanos) / NANOS:.9f}".rstrip("0").rstrip(".")


ROOT = Path(__file__).resolve().parents[2]
BUDGETS = (8192, 16384, 32768)
EFFORTS = ("default", "none", "minimal", "low", "medium", "high", "xhigh")


def effort_spec(spec, effort):
    # "default" omits the field even for models with a configured reasoning effort.
    return {
        **spec,
        "effort": dict.fromkeys(spec["models"].values(), None if effort == "default" else effort),
    }


def admitted(control):
    return control.get("http_status") == 200 and control["outcome"] in (
        "extracted",
        "LENGTH",
        "INVALID",
    )


def compatible(before, after):
    return (
        before["max_tokens"] < after["max_tokens"]
        and {**before, "max_tokens": after["max_tokens"]} == after
    )


def trials(mode, extended=False):
    if extended:
        if mode != "none":
            raise ValueError("Extended trials do not use extraction controls.")
        return suite_trials(True)
    if mode == "only":
        return ("control",)
    return (*TRIALS, "control") if mode == "include" else TRIALS
