"""Common input identity for producers and scorers."""

import hashlib
import json


def fingerprint(files):
    payload = json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
