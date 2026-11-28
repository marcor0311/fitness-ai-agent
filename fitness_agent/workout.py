"""Shared identity and content fingerprint for a Hevy workout."""

import hashlib
import json


def fingerprint(workout):
    return hashlib.sha256(json.dumps(workout, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def key(workout):
    return workout["id"].lower()
