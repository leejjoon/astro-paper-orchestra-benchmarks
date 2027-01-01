"""Generator-visible observations. No scoring rules or expected manuscript here."""

import csv
import io
import random
from decimal import Decimal

SEED = 47219


def inputs():
    # Paired exposure shifts in hundredths of a metre per second. Center the
    # scatter to set a reproducible near-zero residual for this development case.
    rng = random.Random(SEED)
    rows = ["exposure,sample,night1_m_s,night2_m_s,shift_error_m_s"]
    for sample, center in (("Target", 730), ("Comparison", 750)):
        deviations = [rng.randint(10, 55), rng.randint(10, 55)]
        offsets = deviations + [-x for x in deviations]
        rng.shuffle(offsets)
        for i, delta in enumerate(offsets, 1):
            first = rng.randint(-80, 80)
            second = first + center + delta
            rows.append(f"{sample[0]}{i},{sample},{first / 100:.2f},{second / 100:.2f},0.40")
    return {
        "observations.csv": "\n".join(rows) + "\n",
        "correction.csv": "exposure,night2_delta_m_s\nT2,+0.40\n",
    }


def reduce_visits(files, corrected):
    visits = list(csv.DictReader(io.StringIO(files["observations.csv"])))
    if corrected:
        (correction,) = csv.DictReader(io.StringIO(files["correction.csv"]))
        (visit,) = [row for row in visits if row["exposure"] == correction["exposure"]]
        visit["night2_m_s"] = str(
            Decimal(visit["night2_m_s"]) + Decimal(correction["night2_delta_m_s"])
        )
    result = {}
    for sample in ("Target", "Comparison"):
        group = [row for row in visits if row["sample"] == sample]
        value = sum(Decimal(r["night2_m_s"]) - Decimal(r["night1_m_s"]) for r in group)
        variance = sum(Decimal(r["shift_error_m_s"]) ** 2 for r in group)
        result[sample] = value / len(group), variance.sqrt() / len(group)
    target, comparison = result.values()
    result["Residual"] = target[0] - comparison[0], (target[1] ** 2 + comparison[1] ** 2).sqrt()
    return {name: [f"{value:+.2f}", f"{error:.2f}"] for name, (value, error) in result.items()}
