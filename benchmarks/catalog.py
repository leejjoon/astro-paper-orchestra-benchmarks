"""Map each research task to its evaluation suites, independent of execution hosts."""

from dataclasses import dataclass
from typing import Protocol

from .manuscript.suite import ManuscriptSuite


class Suite(Protocol):
    version: int

    def cases(self) -> tuple[str, ...]: ...
    def inputs(self, case: str) -> dict[str, str]: ...
    def evaluate(self, case: str, artifact: dict) -> dict: ...


@dataclass(frozen=True)
class Stage:
    issue: int
    question: str


STAGES = {
    "materials": Stage(5, "Are measurements, provenance and missing fields captured?"),
    "outline": Stage(6, "Can a reviewer trace the argument to the observing records?"),
    "literature": Stage(3, "Does the reading list cover both explanations and respect the cutoff?"),
    "related-work": Stage(4, "Do cited passages support each claim about prior work?"),
    "figures": Stage(7, "Do captions, data, plots and panel references agree?"),
    "writing": Stage(8, "Does the draft preserve results, qualifications and author edits?"),
    "refinement": Stage(9, "Can the author review, accept and reverse changes selectively?"),
    "verification": Stage(10, "Are incorrect numbers and unsupported citations detected?"),
    "manuscript": Stage(11, "Can a second researcher correct a result and rebuild the paper?"),
}


def registered() -> dict[str, Suite]:
    from .literature.suite import LiteratureSuite
    from .materials.suite import MaterialsSuite
    from .outline.suite import OutlineSuite
    from .related_work.suite import AttributionSuite
    from .related_work.synthesis import SynthesisSuite
    from .verification.suite import VerificationSuite

    return {
        "materials.inventory": MaterialsSuite(),
        "manuscript.velocity": ManuscriptSuite(),
        "outline.short": OutlineSuite(),
        "outline.extended": OutlineSuite(extended=True),
        "literature.discovery": LiteratureSuite(),
        "related-work.attribution": AttributionSuite(),
        "related-work.synthesis": SynthesisSuite(),
        "verification.sources": VerificationSuite(),
    }
