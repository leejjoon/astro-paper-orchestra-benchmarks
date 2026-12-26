"""Adapted from Astro Paper Orchestra for offline evidence checks. See NOTICE."""


class ClaimIssue(ValueError):
    """Report a failed constraint without embedding any generated text."""

    def __init__(self, field, rule, message):
        super().__init__(message)
        self.field = field
        self.rule = rule


def claim_rows(plan):
    """Yield the bullet and its link together, rejecting ambiguous alignments."""
    for i, section in enumerate(plan["section_plan"], 1):
        for j, sub in enumerate(section["subsections"], 1):
            bullets = sub["content_bullets"]
            path = f"section_plan.{i - 1}.subsections.{j - 1}.claim_links"
            links = sub.get("claim_links")
            if not isinstance(links, list) or len(links) != len(bullets):
                raise ClaimIssue(
                    path, "bullet_count_mismatch", "Expected one claim link per bullet."
                )
            for k, (text, link) in enumerate(zip(bullets, links), 1):
                field = f"{path}.{k - 1}"
                if not isinstance(link, dict) or link.get("kind") not in (
                    "source",
                    "derived",
                    "question",
                ):
                    raise ClaimIssue(field + ".kind", "invalid_kind", "Invalid claim kind.")
                ids = link.get("evidence_ids")
                if (
                    not isinstance(ids, list)
                    or not all(isinstance(x, str) for x in ids)
                    or len(ids) != len(set(ids))
                    or (not ids and link["kind"] != "question")
                ):
                    raise ClaimIssue(
                        field + ".evidence_ids",
                        "invalid_ids",
                        "Expected distinct evidence IDs for every claim.",
                    )
                if link["kind"] == "question" and not text.rstrip().endswith("?"):
                    raise ClaimIssue(
                        field, "question_mark", "Author questions must end with a question mark."
                    )
                yield f"outline: section {i}, subsection {j}, bullet {k}", text, link


def valid_links(plan, index=None):
    try:
        for _, _, link in claim_rows(plan):
            if index is not None and any(key not in index for key in link["evidence_ids"]):
                return False
        return True
    except ValueError:
        return False
