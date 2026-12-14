#!/usr/bin/env python3
"""Measurements for the CV lab (read only): python tools/measure.py suggest|fields|titles|dupes|qgroups"""
import csv, json, os, random, sqlite3, sys, tempfile
from collections import Counter
from pathlib import Path
SRC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SRC / "apply")); sys.path.insert(0, str(SRC))
os.environ.setdefault("CVLAB_DB", tempfile.mkdtemp() + "/m.sqlite")
from cvlab import facts, fields, dupes, qgroups, core  # noqa: E402


def titles():
    with open(SRC / "jobs_all.csv", newline="", encoding="utf-8-sig") as f:
        return [r["title"] for r in csv.DictReader(f)]


def suggest():
    c = sqlite3.connect(f"file:{SRC/'apply'/'apply.sqlite'}?mode=ro", uri=True)
    qs = c.execute("select label, kind, options from questions").fetchall()
    w = sqlite3.connect(f"file:{SRC/'apply'/'wordings'/'wordings.sqlite'}?mode=ro", uri=True)
    ws = [(l, k, o) for l, k, o in w.execute("select label, kind, options_json from questions")]
    out = {}
    for label, kind, opts in qs + ws:
        try: o = json.loads(opts or "[]")
        except ValueError: o = []
        out.setdefault((label.strip(), kind), o)
    sug = {k: facts.suggest(k[0], k[1], v) for k, v in out.items()}
    n_q = sum(1 for label, kind, _ in qs if sug.get((label.strip(), kind)) or False)
    print(f"questions {len(qs)}; distinct (wording,kind) {len(out)}; distinct wordings with a suggestion {sum(1 for v in sug.values() if v)}; questions that get one {n_q}")
    if len(sys.argv) > 2:
        for (l, k), f in sorted(sug.items(), key=lambda kv: (kv[1] or "", kv[0][0].lower())):
            if f: print(f"{f}\t{l[:110]}")


def fields_():
    ts = titles(); cnt = Counter(); words = Counter()
    for t in ts:
        r = fields.from_title(t); cnt[r[0] if r else "unsure"] += 1
        if r: words[(r[0], r[1].lower())] += 1
    print(len(ts), {k: f"{v} ({100*v/len(ts):.1f}%)" for k, v in cnt.most_common()})
    print(words.most_common(25))


def sample(seed, n):
    ts = sorted(set(titles())); rnd = random.Random(seed); return rnd.sample(ts, n)


if __name__ == "__main__":
    {"suggest": suggest, "fields": fields_}.get(sys.argv[1], lambda: None)()
    if sys.argv[1] == "titles":
        for i, t in enumerate(sample(int(sys.argv[2]), int(sys.argv[3]))): print(f"{i}\t{t}")
