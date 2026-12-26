"""Score a single saved candidate with the same checks used in full-suite reports."""

import json
from dataclasses import dataclass

from . import extended_score, score
from .cases import case_for, suite_trials
from .claims import valid_links
from .evidence import evidence_index
from .materials import inventory


@dataclass(frozen=True)
class OutlineSuite:
    extended: bool = False
    version = 1

    def cases(self):
        return suite_trials(self.extended)

    def inputs(self, case):
        if case not in self.cases():
            raise ValueError(f"Unknown case {case!r} for this suite")
        return case_for(case).files()

    def index(self, case):
        files = self.inputs(case)
        return evidence_index(
            inventory(
                idea=files["idea.md"],
                experimental_log=files["experimental_log.md"],
                user_figures=json.loads(files["figures_info.json"]),
            )
        )

    def evaluate(self, case, artifact):
        index = self.index(case)
        rubric = extended_score if self.extended else score
        try:
            if not valid_links(artifact, index):
                raise ValueError("Invalid or unknown claim links")
            return rubric.evaluate(case, artifact, index)
        except (AttributeError, KeyError, IndexError, TypeError) as exc:
            raise ValueError("Incomplete or malformed outline") from exc
