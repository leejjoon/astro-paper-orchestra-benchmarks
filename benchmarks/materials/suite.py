"""Check material inventory artifacts directly against source lines and handwritten expectations."""

import json
import re
from collections import Counter

from ..outline.cases import case_for

LOG = "experimental_log.md"
# Each row gives line, quantity, method, value as written and unit.
EXPECTED = {
    "velocity": (
        (5, "Velocity offset", "Cross correlation", "-2.40", "km/s"),
        (6, "Velocity offset", "Line centroid", "+1.20", "km/s"),
    ),
    "stacking": (
        (4, "Median absolute flux error", "Mean stacking", "9", "counts"),
        (5, "Median absolute flux error", "Median stacking", "5", "counts"),
    ),
    "revision": (
        (4, "Median absolute flux error", "Mean stacking", "3", "counts"),
        (5, "Median absolute flux error", "Median stacking", "5", "counts"),
    ),
    "missing": (),
}


class MaterialsSuite:
    version = 1

    def cases(self):
        return tuple(EXPECTED)

    def inputs(self, case):
        if case not in EXPECTED:
            raise ValueError(f"Unknown materials case {case!r}")
        files = case_for(case).files()
        return {name: files[name] for name in ("idea.md", LOG, "figures_info.json")}

    def evaluate(self, case, artifact):
        files = self.inputs(case)
        if not isinstance(artifact, dict) or artifact.get("schemaVersion") != 1:
            raise ValueError("Expected a schemaVersion 1 material inventory")
        for field in ("passages", "measurements", "figures", "questions"):
            kind = str if field == "questions" else dict
            if not isinstance(artifact.get(field), list) or not all(
                isinstance(x, kind) for x in artifact[field]
            ):
                raise ValueError(f"Invalid inventory field {field}")
        passages = artifact["passages"]
        rows = artifact["measurements"]
        figures = artifact["figures"]
        questions = artifact["questions"]
        expected_lines = [
            (name, n, text)
            for name in ("idea.md", LOG)
            for n, text in enumerate(files[name].splitlines(), 1)
            if text.strip()
        ]
        expected_figures = json.loads(files["figures_info.json"])
        ids = [row.get("id") for row in passages + rows + figures]

        def fields(records, keys):
            return Counter(tuple(row.get(k) for k in keys) for row in records)

        try:
            checks = {
                "sources": fields(passages, ("source", "line", "text")) == Counter(expected_lines),
                "unique_ids": all(isinstance(key, str) and key for key in ids)
                and len(set(ids)) == len(ids),
                "measurements": fields(rows, ("line", "quantity", "method", "value", "unit"))
                == Counter(EXPECTED[case]),
                "links": all(
                    m.get("source") == LOG
                    and any(
                        p.get("id") == m.get("passageId")
                        and p.get("source") == LOG
                        and p.get("line") == m.get("line")
                        for p in passages
                    )
                    for m in rows
                ),
                "figures": fields(figures, ("name", "caption"))
                == fields(expected_figures, ("name", "caption")),
            }
        except TypeError as exc:
            raise ValueError(
                "Inventory records must contain scalar coordinates and values"
            ) from exc
        if case == "missing":
            checks["passband_gap"] = any(
                re.search(r"passband|experimental_log\.md line 2\b", q, re.I) for q in questions
            )
        if case != "velocity":
            checks["uncertainty_gap"] = any("uncertaint" in q.casefold() for q in questions)
        return {"strict": all(checks.values()), "checks": checks}
