"""Cassettes: record model calls once, replay them without network or key.

A cassette is a JSONL file. The first line is the header (model, partition,
k, max_turns, max_chars, effort, max_tokens and the recording date). Then:
  call lines  run key, take, call index, SHA-256 of the request
              (base.request_fingerprint) and the normalized response;
  run lines   run key, take and number of calls, written when a run ends.
A take is one attempt at a run. Only complete takes count (a run line with
all its calls present), and for each run the latest complete take wins. A
run cut short (by the spending cap, an error or a closed terminal) is never
replayed and never served as cache. Numbers must be finite: the writer uses
allow_nan=False. No paths and no thinking blocks go in.

ReplayBackend answers from a cassette and fails loudly when an entry is
missing or the request changed (code, prompt or tool output): it never falls
back to the network. RecordingBackend wraps a live or scripted backend and
writes each call as it happens. Given a loaded cassette as cache, it serves a
run from it only while every request matches; if a later call of a cached run
differs, it raises CacheDiverged before calling the wrapped backend, so a live
call never carries a history rebuilt from the cassette (which has no thinking
blocks). The caller then restarts that run live with restart(key).
"""

import json
import os
from collections import defaultdict

from .base import Response, request_fingerprint

FORMAT = 2
# Settings a recording is only valid for. effort and max_tokens change what the
# model answers without changing the request fingerprint, so they live here.
MATCH_FIELDS = ("model", "partition", "k", "max_turns", "max_chars", "effort", "max_tokens")


class CassetteMiss(LookupError):
    pass


class CassetteMismatch(ValueError):
    pass


class CacheDiverged(RuntimeError):
    pass


def _line(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def _read(path):
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    if not rows or rows[0].get("type") != "header":
        raise CassetteMismatch("not a cassette (no header line)")
    header = rows[0]
    if header.get("format") != FORMAT:
        raise CassetteMismatch("cassette format %r, expected %r; record the cassette again"
                               % (header.get("format"), FORMAT))
    by_take = defaultdict(dict)
    complete = {}
    max_take = defaultdict(int)
    for row in rows[1:]:
        key, take = row["key"], row["take"]
        max_take[key] = max(max_take[key], take)
        if row["type"] == "call":
            by_take[(key, take)][row["index"]] = (row["request_sha256"], row["response"])
        elif row["type"] == "run" and take >= complete.get(key, (0, 0))[0]:
            complete[key] = (take, row["calls"])
    calls = {}
    for key, (take, n) in complete.items():
        entries = by_take[(key, take)]
        if all(i in entries for i in range(n)):
            for i in range(n):
                calls[(key, i)] = entries[i]
    return header, calls, max_take


def load_cassette(path):
    """(header, {(key, index): (request_sha256, record)}) from complete takes only."""
    header, calls, _ = _read(path)
    return header, calls


class CassetteWriter:
    """Appends to a cassette; creates it with its header if needed."""

    def __init__(self, path, header, fresh=False):
        """fresh=True rewrites the file; otherwise an existing cassette must match."""
        self.path = path
        fields = {f: header.get(f) for f in MATCH_FIELDS}
        self._takes = defaultdict(int)
        if not fresh and os.path.exists(path) and os.path.getsize(path):
            existing, _, self._takes = _read(path)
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

    def begin(self, key):
        self._takes[key] += 1
        return self._takes[key]

    def write_call(self, key, take, index, sha, response):
        self._write({"type": "call", "key": key, "take": take, "index": index, "request_sha256": sha,
                     "response": response.to_record()})

    def write_run(self, key, take, calls):
        self._write({"type": "run", "key": key, "take": take, "calls": calls})

    def _write(self, record):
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
            raise CassetteMiss("no complete recording of call %d for run %s; record the cassette again"
                               % (index, key))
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
        self._take = {}  # key -> take being recorded live
        self._no_cache = set()

    def complete(self, system, messages, tools, key=None):
        index = self._next[key]
        self._next[key] += 1
        sha = request_fingerprint(system, tools, messages)
        if key not in self._take and key not in self._no_cache:
            hit = self.cache.get((key, index))
            if hit is not None and hit[0] == sha:
                self.cached_calls += 1
                return Response.from_record(hit[1])
            if index > 0:
                raise CacheDiverged("run %s left its recording at call %d" % (key, index))
        if key not in self._take:
            self._take[key] = self.writer.begin(key)
        response = self.inner.complete(system, messages, tools, key)
        self.writer.write_call(key, self._take[key], index, sha, response)
        return response

    def restart(self, key):
        """Run `key` again from its first call, live, ignoring the cache."""
        self._no_cache.add(key)
        self._next[key] = 0
        self._take.pop(key, None)

    def finish_run(self, key):
        """Mark the live take of `key` complete. A run served from cache writes nothing."""
        if key in self._take:
            self.writer.write_run(key, self._take[key], self._next[key])
