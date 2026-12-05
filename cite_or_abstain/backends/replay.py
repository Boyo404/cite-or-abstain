"""Cassettes: record model calls once, replay them without network or key.

A cassette is a JSONL file. The first line is the header (model, partition,
k, max_turns, max_chars and the recording date); every other line is one
call: the run key, the call index within the run, the SHA-256 of the request
(base.request_fingerprint) and the normalized response. Numbers must be
finite: the writer uses allow_nan=False. No paths and no thinking blocks go
in, only what the model said and what it cost.

ReplayBackend answers from a cassette and fails loudly when an entry is
missing or the request changed (code, prompt or tool output): it never falls
back to the network. RecordingBackend wraps a live or scripted backend,
writes each call as it happens and, given a loaded cassette as cache, serves
calls whose request is unchanged without calling the wrapped backend.
"""

import json
import os
from collections import defaultdict

from .base import Response, request_fingerprint

FORMAT = 1
MATCH_FIELDS = ("model", "partition", "k", "max_turns", "max_chars")


class CassetteMiss(LookupError):
    pass


class CassetteMismatch(ValueError):
    pass


def _line(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def load_cassette(path):
    """(header, {(key, index): (request_sha256, record)}); later lines win."""
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    if not rows or rows[0].get("type") != "header":
        raise CassetteMismatch("not a cassette (no header line)")
    header = rows[0]
    if header.get("format") != FORMAT:
        raise CassetteMismatch("cassette format %r, expected %r" % (header.get("format"), FORMAT))
    calls = {}
    for row in rows[1:]:
        calls[(row["key"], row["index"])] = (row["request_sha256"], row["response"])
    return header, calls


class CassetteWriter:
    """Appends calls to a cassette; creates it with its header if needed."""

    def __init__(self, path, header, fresh=False):
        """fresh=True rewrites the file; otherwise an existing cassette must match."""
        self.path = path
        fields = {f: header.get(f) for f in MATCH_FIELDS}
        if not fresh and os.path.exists(path) and os.path.getsize(path):
            existing, _ = load_cassette(path)
            diff = [f for f in MATCH_FIELDS if existing.get(f) != fields[f]]
            if diff:
                raise CassetteMismatch("the cassette was recorded with other settings: %s" % ", ".join(diff))
            self.header = existing
            self._fh = open(path, "a", encoding="utf-8", newline="\n")
        else:
            self.header = dict(header, type="header", format=FORMAT)
            self._fh = open(path, "w", encoding="utf-8", newline="\n")
            self._fh.write(_line(self.header))
            self._fh.flush()

    def write_call(self, key, index, sha, response):
        record = {"type": "call", "key": key, "index": index, "request_sha256": sha,
                  "response": response.to_record()}
        self._fh.write(_line(record))
        self._fh.flush()

    def close(self):
        self._fh.close()


class ReplayBackend:
    name = "replay"

    def __init__(self, path):
        if not os.path.exists(path):
            raise FileNotFoundError("no cassette at %s" % path)
        self.header, self._calls = load_cassette(path)
        self.model = self.header.get("model")
        self._next = defaultdict(int)

    def complete(self, system, messages, tools, key=None):
        index = self._next[key]
        self._next[key] += 1
        entry = self._calls.get((key, index))
        if entry is None:
            raise CassetteMiss("no recorded call %d for run %s" % (index, key))
        sha, record = entry
        if sha != request_fingerprint(system, tools, messages):
            raise CassetteMismatch(
                "call %d of run %s differs from the recording (prompt, tools or tool output changed); "
                "record the cassette again" % (index, key))
        return Response.from_record(record)


class RecordingBackend:
    def __init__(self, inner, writer, cache=None):
        self.inner = inner
        self.writer = writer
        self.cache = cache or {}
        self.name = inner.name
        self.model = inner.model
        self.cached_calls = 0
        self._next = defaultdict(int)

    def complete(self, system, messages, tools, key=None):
        index = self._next[key]
        self._next[key] += 1
        sha = request_fingerprint(system, tools, messages)
        hit = self.cache.get((key, index))
        if hit is not None and hit[0] == sha:
            self.cached_calls += 1
            return Response.from_record(hit[1])
        response = self.inner.complete(system, messages, tools, key)
        self.writer.write_call(key, index, sha, response)
        return response
