"""Run Paper Orchestra's numerical and full-paper checks on synthetic drafts."""

import argparse
import asyncio
import json
import logging
import sqlite3
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from adapters.literature import revision
from adapters.scicollab.attribution import TEXT, record, select
from benchmarks.__main__ import fingerprint
from benchmarks.related_work.cases import encode
from benchmarks.related_work.library import SELECTIONS
from benchmarks.related_work.suite import TRIALS
from benchmarks.verification.materials import CONTROLS, fixed, synthesis

EVIDENCE = record(node_id=TEXT, quote=TEXT)
RESULT = record(
    claim_id=TEXT,
    attributed_claim=TEXT,
    verdict={
        "type": "string",
        "enum": ["supported", "partially_supported", "not_supported", "names_only"],
    },
    explanation=TEXT,
    evidence={"type": "array", "items": EVIDENCE},
)
SCHEMA = record(results={"type": "array", "items": RESULT})


def jobs(saved):
    groups = defaultdict(dict)
    for name, t in TRIALS.items():
        groups[t.study][name] = fixed(name)
    for name, (topic, _, _) in CONTROLS.items():
        groups[topic][name] = fixed(name)
    if saved:
        frozen = json.loads((saved / "blinded.json").read_text())["openings"]
        for rid, entry in sorted(frozen.items()):
            if fingerprint(entry)[:16] != rid:
                raise ValueError("Changed synthesis review packet")
            from benchmarks.related_work.library import eligible, inputs

            matches = [n for n in SELECTIONS if eligible(inputs(n))[1] == entry["passages"]]
            if len(matches) != 1:
                raise ValueError("Expected synthetic evidence from one synthesis selection")
            case = matches[0]
            groups[SELECTIONS[case][0] + "-synthesis"]["draft-" + rid] = synthesis(
                case, entry["draft"]
            )
    return groups


def index(root, files):
    """Small local Papertrail-compatible index. No network, real IDs or resident corpus."""
    from citations.bibliography import bib_bibcodes
    from citations.corpus import Corpus

    folder = root / "data"
    folder.mkdir()
    ids = bib_bibcodes(files["references.bib"])
    db = sqlite3.connect(folder / "kb.sqlite")
    db.executescript("""
        CREATE TABLE docs(doc_id TEXT PRIMARY KEY,has_fulltext INTEGER);
        CREATE TABLE nodes(id INTEGER PRIMARY KEY,doc_id TEXT,node_id TEXT,kind TEXT,
                           block_type TEXT,parent_title TEXT,text TEXT,page INTEGER);
    """)
    docs = json.loads(files["papers.json"])
    for key, sections in docs.items():
        db.execute("INSERT INTO docs VALUES (?,1)", (ids[key],))
        for i, (title, body) in enumerate(sections, 1):
            db.execute(
                "INSERT INTO nodes VALUES (NULL,?,?,'leaf','paragraph',?,?,0)",
                (ids[key], f"p{i}", title, body),
            )
    db.commit()
    db.close()
    with Corpus(str(root)) as corpus:
        # An existing section map keeps full mode focused on verdicts, without
        # requesting a second output (an optional summary) on the first read.
        for key, sections in docs.items():
            summary = {"section_map": [{"section": title, "about": title} for title, _ in sections]}
            corpus.save_summary(ids[key], summary, "index", claim_free=True)


def verify(checker, files):
    from utils.factcheck import artifact_check, check

    tex = files["draft.tex"]
    sources = {key: files[key] for key in ("idea.md", "experimental_log.md")}
    numbers = check(tex, sources)
    artifacts = artifact_check(tex)
    checked = checker.check(tex, files["references.bib"], mode="full", log=lambda _: None)
    return {
        "inputs_sha256": fingerprint(files),
        "factcheck": numbers,
        "artifacts": artifacts,
        "citecheck": checked.rows,
        "calls": checked.stats.calls["full"],
    }


def run_group(root, topic, cases, provider, model):
    from citations import CitationChecker, Corpus
    from scicollab.model_gateway import GenerateRequest

    folder = root / topic
    folder.mkdir(mode=0o700)
    index(folder, next(iter(cases.values())))
    calls = 0

    def ask(prompt):
        nonlocal calls
        calls += 1
        body = GenerateRequest(
            callId=f"check-{calls}",
            runId=topic,
            maxTokens=min(8192, model.max_output_tokens or 8192),
            messages=[{"role": "user", "content": prompt}],
            responseSchema=SCHEMA,
        )
        provider.validate(body)
        start = time.monotonic()
        try:
            status, reply = asyncio.run(provider.send(model, body))
        except Exception as exc:
            status, reply = type(exc).__name__, None
        data = {
            "request": body.model_dump(),
            "reply": reply,
            "status": status,
            "seconds": round(time.monotonic() - start, 3),
        }
        (folder / f"call-{calls:03}.json").write_text(encode(data))
        print(topic, calls, status, data["seconds"], flush=True)
        if status == "REJECTED":
            raise RuntimeError("Provider rejected the request")
        return reply["json"] if status == "COMPLETED" else None

    with Corpus(str(folder)) as corpus:
        checker = CitationChecker(corpus, ask, model.model, folder / "cache.json")
        for name, files in cases.items():
            candidate = verify(checker, files)
            (folder / f"{name}.json").write_text(encode(candidate))
    return calls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("app", "backend", "registry", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--synthesis", type=Path, help="Optional private synthetic pilot directory")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    sys.path[:0] = [str(args.app.resolve()), str(args.backend.resolve() / "src")]
    from citations.manuscript import cite_occurrences
    from scicollab.model_providers import load_providers

    logging.getLogger("httpx").setLevel(logging.WARNING)
    ((provider, model),) = select(load_providers(args.registry), [args.model])
    if model.model not in (asyncio.run(provider.discover()) or set()):
        raise ValueError("Internal model unavailable")
    groups = jobs(args.synthesis)
    all_files = [f for cases in groups.values() for f in cases.values()]
    limit = sum(len({c["key"] for c in cite_occurrences(f["draft.tex"])}) for f in all_files)
    print(
        len(all_files), "drafts, at most", limit, "zero-price full reads before caching", flush=True
    )
    if not args.execute:
        return
    manifest = {
        "version": 1,
        "application": revision(args.app),
        "backend": revision(args.backend),
        "benchmark": revision(Path.cwd()),
        "model": model.model,
        "effort": model.reasoning_effort,
        "mode": "full",
        "stream": model.stream,
        "price_version": model.price_version,
        "groups": {t: list(g) for t, g in groups.items()},
    }
    args.out.mkdir(mode=0o700, parents=True)
    (args.out / "manifest.json").write_text(encode(manifest))
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(run_group, args.out, t, g, provider, model) for t, g in groups.items()
        ]
        print(sum(f.result() for f in futures), "full reads")


if __name__ == "__main__":
    main()
