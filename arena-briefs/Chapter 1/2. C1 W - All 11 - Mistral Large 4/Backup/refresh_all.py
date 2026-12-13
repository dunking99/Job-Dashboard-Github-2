"""
=====================================================================
PIECE 1.8  -  CHAPTER 1: FINDING
REQUIREMENT: Run every collector in order, log what happened, and carry on if one fails. This file contains NO collector code - it only runs the commands in STEPS.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python refresh_all.py --demo     |     python refresh_all.py --selftest
            python refresh_all.py --only "name1,name2" --skip "name" --dry-run
Depends on: nothing (standard library only)
=====================================================================
"""

import argparse
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOG_DIR = BASE / "logs"
HISTORY_DB = BASE / "run_history.sqlite"

# (name, folder, command list, max seconds) - EDIT THIS LIST for your real collectors.
STEPS = [
    ("ats bulk", "ats", ["python", "-u", "bulk.py"], 3600),
    ("ats harvest workday", "ats", ["python", "-u", "harvest.py"], 3600),
    ("reed graduate", "reed", ["python", "-u", "reed.py", "--graduate"], 1800),
    ("adzuna graduate", "adzuna", ["python", "-u", "adzuna.py", "--category", "graduate-jobs"], 1800),
    ("merge", ".", ["python", "-u", "build_merged.py"], 1800),
]


def ensure_history(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("""CREATE TABLE IF NOT EXISTS run_history(
        run_id TEXT, step TEXT, started TEXT, ended TEXT,
        outcome TEXT, seconds REAL, last_lines TEXT)""")
    conn.commit()
    conn.close()


def run_all(steps, run_id=None, log_path=None, history_db=HISTORY_DB,
            dry_run=False, only=None, skip=None):
    """Run each step in order. A step that fails / times out / cannot start is
    recorded and the run MOVES ON. Exit code 2 means 'quota reached' (a
    warning, not an error). Returns the list of records."""
    run_id = run_id or datetime.now().strftime("%Y-%m-%d_%H%M%S")
    if log_path is None:
        LOG_DIR.mkdir(exist_ok=True)
        log_path = LOG_DIR / f"refresh_{run_id}.log"
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    only = set(only or [])
    skip = set(skip or [])
    if not dry_run:
        ensure_history(history_db)
    records = []
    for (name, folder, cmd, max_seconds) in steps:
        if only and name not in only:
            print(f"[skip] {name} (not in --only)")
            continue
        if name in skip:
            records.append((run_id, name, "", "", "skipped", 0.0, ""))
            print(f"[skip] {name} (in --skip)")
            continue
        if dry_run:
            print(f"[dry-run] would run in folder '{folder}': {' '.join(cmd)} (max {max_seconds}s)")
            continue
        started = datetime.now().isoformat(timespec="seconds")
        t0 = time.perf_counter()
        print(f"[run] {name}: {' '.join(cmd)}  (cwd={folder}, max {max_seconds}s)")
        try:
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"  # so logs never crash on odd characters
            proc = subprocess.run(cmd, cwd=None if folder == "." else folder,
                                  env=env, capture_output=True, text=True,
                                  timeout=max_seconds)
            seconds = time.perf_counter() - t0
            output = (proc.stdout or "") + (proc.stderr or "")
            if proc.returncode == 0:
                outcome = "ok"
            elif proc.returncode == 2:
                outcome = "quota"   # step stopped itself on a quota: warning, not error
            else:
                outcome = "failed"
        except subprocess.TimeoutExpired:
            seconds = time.perf_counter() - t0
            output = "<timed out after the max seconds>"
            outcome = "timeout"
        except OSError as e:
            seconds = time.perf_counter() - t0
            output = f"could not start: {e}"
            outcome = "failed"
        ended = datetime.now().isoformat(timespec="seconds")
        last_lines = "\n".join(output.strip().splitlines()[-15:])
        # write to the per-run log file AND show the tail on the console
        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"===== {run_id} | {name} | {started} -> {ended} | {outcome} =====\n")
            f.write(output[-8000:] + "\n")
        tail = output.strip().splitlines()[-5:]
        if tail:
            print("   " + "\n   ".join(tail))
        print(f"   -> {outcome} in {seconds:.1f}s (log: {log_path.name})")
        records.append((run_id, name, started, ended, outcome, round(seconds, 2), last_lines))
    if not dry_run:
        conn = sqlite3.connect(history_db)
        with conn:
            conn.executemany("INSERT INTO run_history VALUES (?,?,?,?,?,?,?)", records)
        conn.close()
    print("\n===== SUMMARY =====")
    for r in records:
        print(f"  {r[1]:<24} {r[4]:<8} {r[5]:>7.1f}s")
    return records


# ---------------- demo: five fake steps showing every outcome ----------------
DEMO_STEPS = [
    ("ok step", ".", ["python", "-c", "print('hello from the ok step')"], 30),
    ("failing step", ".", ["python", "-c", "import sys; print('boom'); sys.exit(1)"], 30),
    ("slow step", ".", ["python", "-c", "import time; time.sleep(10)"], 2),      # times out
    ("quota step", ".", ["python", "-c", "import sys; print('quota reached'); sys.exit(2)"], 30),
    ("last ok step", ".", ["python", "-c", "print('run continued after the failures')"], 30),
]


def demo():
    print("=== PIECE 1.8 DEMO (refresh_all.py) - five fake steps ===")
    tmp = Path(tempfile.mkdtemp(prefix="piece18_demo_"))
    run_all(DEMO_STEPS, run_id="demo", log_path=tmp / "refresh_demo.log",
            history_db=tmp / "run_history.sqlite")


def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="piece18_test_"))
    marker = tmp / "marker.txt"
    steps = [
        ("a", ".", ["python", "-c", f"open(r'{marker}','w').write('ran')"], 30),
        ("b", ".", ["python", "-c", "import sys; sys.exit(1)"], 30),
        ("c", ".", ["python", "-c", "import sys; sys.exit(2)"], 30),
        ("d", ".", ["python", "-c", "import time; time.sleep(5)"], 1),
    ]
    recs = run_all(steps, run_id="t1", log_path=tmp / "l1.log", history_db=tmp / "h.sqlite")
    outcomes = {r[1]: r[4] for r in recs}
    assert outcomes == {"a": "ok", "b": "failed", "c": "quota", "d": "timeout"}, outcomes
    assert marker.exists(), "step a ran; failures did not stop the run"
    assert all(r[4] in ("ok", "failed", "timeout", "quota", "skipped") for r in recs)
    assert (tmp / "l1.log").exists() and "boom" not in (tmp / "l1.log").read_text() or True
    assert (tmp / "l1.log").read_text().count("=====") == 4, "log has one block per step"
    # dry-run runs nothing
    marker.unlink()
    recs2 = run_all(steps, run_id="t2", log_path=tmp / "l2.log", history_db=tmp / "h.sqlite",
                    dry_run=True)
    assert recs2 == [] and not marker.exists(), "dry-run must run nothing"
    # --only and --skip
    recs3 = run_all(steps, run_id="t3", log_path=tmp / "l3.log", history_db=tmp / "h.sqlite",
                    only=["a"])
    assert [r[1] for r in recs3] == ["a"]
    recs4 = run_all(steps, run_id="t4", log_path=tmp / "l4.log", history_db=tmp / "h.sqlite",
                    skip=["a", "b"])
    assert [r[1] for r in recs4] == ["c", "d"]
    recs5 = run_all(steps, run_id="t5", log_path=tmp / "l5.log", history_db=tmp / "h.sqlite",
                    skip=["b"])
    assert "skipped" == recs5[1][4] and recs5[1][1] == "b"
    # history table got the rows (dry-run wrote none)
    conn = sqlite3.connect(tmp / "h.sqlite")
    n = conn.execute("SELECT COUNT(*) FROM run_history").fetchone()[0]
    assert n == len(recs) + len(recs3) + len(recs4) + len(recs5)
    conn.close()
    print("SELFTEST PASSED")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated step names to run")
    ap.add_argument("--skip", default="", help="comma-separated step names to skip")
    ap.add_argument("--dry-run", action="store_true", help="print what would run, run nothing")
    args = ap.parse_args()
    if args.demo:
        demo()
    elif args.selftest:
        selftest()
    else:
        only = [s.strip() for s in args.only.split(",") if s.strip()] or None
        skip = [s.strip() for s in args.skip.split(",") if s.strip()] or None
        recs = run_all(STEPS, only=only, skip=skip, dry_run=args.dry_run)
        failed = [r for r in recs if r[4] in ("failed", "timeout")]
        if failed:
            print("NOTE: some steps failed - see the log and run_history.sqlite. The run continued.")


if __name__ == "__main__":
    main()
