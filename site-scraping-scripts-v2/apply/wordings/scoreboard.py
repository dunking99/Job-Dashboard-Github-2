"""Score the auto-fill's answers against gold.csv (300 marked real questions). Read-only.

    python -u wordings/scoreboard.py            # scores, plus every wrong answer in half A
    python -u wordings/scoreboard.py --missed   # also list half A's questions left blank by mistake
    python -u wordings/scoreboard.py --show-b   # list half B too (don't do this while writing rules)
    python -u wordings/scoreboard.py --ai [MODEL]   # let the AI match unknown wordings (uses requests)

Half A is for writing rules. Half B is the check, so its questions are not listed by default.
Each gold row has `expected`: BLANK, =text (a typed box), or the right choice(s):
" || " separates acceptable alternatives, " && " joins ticks that must all be made.
Where no country is named and no job location is known, Alex's choice is to assume UK/EU.
"""
import argparse
import collections
import csv
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import apply  # noqa: E402
from fillers import engine  # noqa: E402


def memory_db():
    """The real apply database in memory, without taught links or saved answers."""
    c = sqlite3.connect(":memory:")
    sqlite3.connect(f"file:{HERE.parent / 'apply.sqlite'}?mode=ro", uri=True).backup(c)
    c.execute("DELETE FROM answers")
    c.execute("DELETE FROM fact_links")
    return c


def filled(c, me, row):
    """What the filler would put in: a list of ticked choices or typed text; [] = left blank."""
    label, opts = row["label"], json.loads(row["options_json"])
    if engine.SIGN_RE.search(label) or engine.SKIP_RE.search(label):
        return []
    ans, _ = engine.answer(c, me, "", row["company"], row["field"], label, row["kind"], opts)
    if ans is None or ans == "":
        return []
    if row["expected"].startswith("="):
        return [str(ans)]
    wanted = str(ans).split(";") if row["kind"] == "multichoice" else [str(ans)]
    return [o for o in (apply.best_option(w.strip(), opts)[0] for w in wanted) if o]


def judge(expected, got):
    """right / wrong / missed (should have filled) / blank (rightly left)."""
    if expected == "BLANK":
        return "wrong" if got else "blank"
    if not got:
        return "missed"
    accepted = [set(a.split(" && ")) for a in expected.lstrip("=").split(" || ")]
    if set(got) in accepted:
        return "right"
    return "missed" if any(set(got) < a for a in accepted) else "wrong"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--missed", action="store_true")
    ap.add_argument("--show-b", action="store_true")
    ap.add_argument("--ai", nargs="?", const="", metavar="MODEL")
    args = ap.parse_args()
    ai, asked = apply.wording_ai, {}
    if args.ai is None:
        ai.suggest = lambda label, options=None: None
    else:
        settings = ai.ai_client.settings()
        settings["AI_MODEL"] = args.ai or settings["AI_MODEL"]
        ai.ai_client.settings = lambda: settings
        print(f"AI matching with {settings['AI_MODEL']}")
        real = ai.suggest

        def suggest(label, options=None):
            asked[label] = real(label, options)
            return asked[label]
        ai.suggest = suggest
    c, me = memory_db(), apply.load_me()
    rows = list(csv.DictReader(open(HERE / "gold.csv", newline="", encoding="utf-8-sig")))
    total = collections.defaultdict(collections.Counter)
    by_type = collections.defaultdict(collections.Counter)
    listed = []
    for n, row in enumerate(rows, 1):
        got = filled(c, me, row)
        verdict = judge(row["expected"], got)
        total[row["half"]][verdict] += 1
        by_type[row["type"]][verdict] += 1
        if got and asked.get(row["label"]):
            total["ai" + row["half"]][verdict] += 1
            print(f"  AI #{row['id']} {verdict.upper():5} {asked[row['label']]:16} {row['half']}"
                  + (f"  {' '.join(row['label'].split())[:70]} -> {got[0][:30]}" if row["half"] == "A" else ""))
        if verdict == "wrong" or (args.missed and verdict == "missed"):
            listed.append((row, got, verdict))
        if n % 100 == 0:
            print(f"[{n}/{len(rows)}]")

    print(f"\n{'type':18}{'right':>7}{'wrong':>7}{'missed':>8}{'rightly blank':>15}")
    for t, k in sorted(by_type.items(), key=lambda x: -sum(x[1].values())):
        print(f"{t[:17]:18}{k['right']:>7}{k['wrong']:>7}{k['missed']:>8}{k['blank']:>15}")
    for half in "AB":
        k = total[half]
        want = k["right"] + k["missed"]
        print(f"\nHalf {half}: {sum(k.values())} questions. Right {k['right']} of {want} that have an answer, "
              f"WRONG {k['wrong']}, missed {k['missed']}, rightly blank {k['blank']}.")
    if args.ai is not None:
        print(f"\nAI asked about {len(asked)} wordings, named a type for {sum(bool(v) for v in asked.values())}. "
              f"Boxes it filled: A {dict(total['aiA'])}, B {dict(total['aiB'])}")
    shown = [x for x in listed if args.show_b or x[0]["half"] == "A"]
    print(f"\n{len(shown)} listed ({'both halves' if args.show_b else 'half A only'}):")
    for row, got, verdict in shown:
        print(f"  {verdict.upper():6} #{row['id']} {' '.join(row['label'].split())[:90]}\n"
              f"         filled: {' && '.join(got)[:60] or '(blank)'}   should be: {row['expected'][:60]}"
              f"{'  [' + row['note'] + ']' if row['note'] else ''}")


if __name__ == "__main__":
    main()
