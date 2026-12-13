"""Tests for Jobs In. Run from the jobs_in folder:   python -m unittest discover -s tests -v
Only fake finders (tests/fakefinder.py) on temporary ports and made-up databases in a temporary folder are used:
no real scraper runs and no job site is contacted. Expected values were typed by hand from the made-up data."""
import ast
import http.client
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
JOBS_IN = HERE.parent
sys.path.insert(0, str(JOBS_IN))
sys.path.insert(0, str(HERE))
import catalogue  # noqa: E402
import dbcheck  # noqa: E402
import engine as engine_mod  # noqa: E402
import server as server_mod  # noqa: E402
from engine import Engine  # noqa: E402
from fakefinder import FakeFinder, make_db  # noqa: E402
from store import Store  # noqa: E402

TODAY = date.today().isoformat()
DAY = 86400


class World:
    """A temporary folder with some fake sites: each a fake finder, a data folder and a made-up database."""

    def __init__(self, specs, starter=None, max_parallel=None):
        self.tmp = Path(tempfile.mkdtemp(prefix="jobsin-test-"))
        self.fakes, sites = {}, []
        for spec in specs:
            key = spec["key"]
            folder = self.tmp / key
            folder.mkdir()
            db = folder / (key + ".sqlite")
            kind = spec.get("kind", "finder")
            if kind == "finder":
                self.fakes[key] = FakeFinder(spec.get("open", 4), spec.get("all", 5), chrome=spec.get("needs") == "chrome",
                                             script=spec.get("needs") == "script")
            self.build_db(db, spec.get("db", "ok"))
            meta = {"fields": catalogue.STD, "resume": ("yes", "resume ok"), "needs": spec.get("needs", ""),
                    "needs_why": "needs a window" if spec.get("needs") else "", "needs_do": "do the thing" if spec.get("needs") else "",
                    "script_path": "/api/unihub/script" if spec.get("needs") == "script" else ""}
            sites.append(catalogue._site(key, spec.get("label", key.title()), self.fakes[key].port if kind == "finder" else None,
                                         folder, db, meta, kind))
        self.sites = sites
        self.store_path = self.tmp / "jobs_in.sqlite"
        self.starter = starter
        self.new_engine(max_parallel)

    def new_engine(self, max_parallel=None):
        """A fresh Store and Engine on the same file: what a restarted server looks like."""
        self.store = Store(self.store_path)
        self.engine = Engine(self.sites, self.store, starter=self.starter)
        if max_parallel:
            self.store.put("max_parallel", max_parallel)
        return self.engine

    def build_db(self, db, kind):
        if kind == "ok":
            make_db(db, [
                {"closing_date": "2999-01-01", "description": "x", "apply_url": "u", "first_seen": "2025-03-01"},
                {"closing_date": "", "description": "_unknown_", "apply_url": "_unknown_", "first_seen": None},
                {"closing_date": "2000-01-01", "description": "y", "apply_url": "u", "first_seen": "2025-04-02 10:00"},
                {"closing_date": None, "description": None, "apply_url": "u", "first_seen": "2025-02-01"},
                {"closing_date": "_unknown_", "description": "z", "apply_url": "u", "first_seen": None}])
        elif kind == "empty":
            db.write_bytes(b"")
        elif kind == "garbage":
            db.write_bytes(b"this is not a database at all " * 40)
        elif kind == "notable":
            import sqlite3
            con = sqlite3.connect(str(db))
            con.execute("CREATE TABLE other(a)")
            con.commit()
            con.close()
        elif kind == "narrow":
            import sqlite3
            con = sqlite3.connect(str(db))
            con.execute("CREATE TABLE jobs(job_id TEXT, title TEXT)")
            con.execute("INSERT INTO jobs VALUES('1','a')")
            con.commit()
            con.close()
        elif kind == "zero":
            make_db(db, [])
        # "missing": no file at all

    def close(self):
        for f in self.fakes.values():
            try:
                f.shutdown()
            except Exception:
                pass
        self.engine.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_of(self, key):
        return self.store.latest(key)

    def row(self, key):
        return next(r for r in self.engine.state()["sites"] if r["key"] == key)

    def tick(self, n=1):
        for _ in range(n):
            self.engine.tick(force_facts=True)


def sites_spec(*keys, **kw):
    return [dict(key=k, **kw) for k in keys]


class Base(unittest.TestCase):
    def tearDown(self):
        w = getattr(self, "w", None)
        if w:
            w.close()


# ------------------------------------------------------------------------------------------------ queueing
class QueueTests(Base):
    def test_runs_up_to_the_limit_and_carries_on_as_each_finishes(self):
        self.w = w = World(sites_spec("a", "b", "c", "d"), max_parallel=2)
        res = w.engine.enqueue("selected", ["a", "b", "c", "d"])
        self.assertEqual([q["key"] for q in res["queued"]], ["a", "b", "c", "d"])
        w.tick()
        self.assertEqual([len(w.fakes[k].start_calls) for k in "abcd"], [1, 1, 0, 0])      # two at once, the rest wait
        self.assertEqual(w.row("c")["state"], "queued")
        w.fakes["a"].emit("[1/3] [new] J1 - Acme", "[2/3] [refreshed] J2 - Acme", "[3/3] [new] J3 - Acme")
        w.fakes["a"].complete("Finished.")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "done")
        self.assertEqual((w.run_of("a")["new"], w.run_of("a")["refreshed"]), (2, 1))
        self.assertEqual(len(w.fakes["c"].start_calls), 1)                                 # c took the free place at once
        self.assertEqual(len(w.fakes["d"].start_calls), 0)
        w.fakes["b"].complete()
        w.fakes["c"].complete()
        w.tick()
        self.assertEqual(len(w.fakes["d"].start_calls), 1)

    def test_asking_twice_gives_one_run(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        again = w.engine.enqueue("site", ["a"])
        self.assertEqual(again["queued"], [])
        self.assertIn("Already", again["skipped"][0]["reason"])
        w.tick()
        w.engine.enqueue("site", ["a"])
        w.tick()
        self.assertEqual(len(w.fakes["a"].start_calls), 1)
        self.assertEqual(len(w.store.history("a")), 1)

    def test_options_are_cleaned_and_passed_on(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"], {"a": {"limit": "25", "mode": "all", "evil": 1, "delay": 0, "types": ["Graduate job"]}})
        w.tick()
        sent = w.fakes["a"].start_calls[0]
        self.assertEqual(sent["limit"], 25)
        self.assertEqual(sent["mode"], "all")
        self.assertNotIn("evil", sent)
        self.assertEqual(sent["delay"], 1)                  # clamped up to the form's minimum
        self.assertEqual(sent["types"], ["Graduate job"])

    def test_a_failing_site_does_not_stop_the_others(self):
        self.w = w = World(sites_spec("a", "b"), max_parallel=1)
        w.engine.enqueue("selected", ["a", "b"])
        w.tick()
        w.fakes["a"].emit("Traceback (most recent call last):", "ValueError: the site changed its layout")
        w.fakes["a"].complete("The scraper stopped with an error (exit code 3). See the log.")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "failed")
        self.assertEqual(len(w.fakes["b"].start_calls), 1)                  # b went on
        row = w.row("a")
        self.assertEqual(row["state"], "failed")
        issue = next(i for i in row["issues"] if i["code"] == "last_failed")
        self.assertIn("exit code 3", issue["text"])
        self.assertIn("layout", issue["text"])                               # the last error line from the log
        self.assertIn("run again", issue["action"])
        self.assertEqual(row["issues"][0]["level"], "problem")
        self.assertGreater(row["attention"], w.row("b")["attention"])

    def test_some_jobs_failed_counts_as_finished_with_a_warning(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].complete("Finished, but some jobs failed. Run it again to retry them.")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "partial")
        self.assertIn("partial", [i["code"] for i in w.row("a")["issues"]])

    def test_a_blocked_site(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].complete("Stopped: the site blocked the run (see the log).")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "blocked")
        row = w.row("a")
        self.assertEqual(row["state"], "blocked")
        issue = row["issues"][0]
        self.assertEqual(issue["code"], "blocked")
        self.assertIn("blocked the last update", issue["text"])
        self.assertIn("Wait a few hours", issue["action"])
        plan = w.engine.plan("due", [])                              # bulk updates leave a blocked site alone
        self.assertEqual(plan["auto"], [])
        self.assertIn("blocked the last update", plan["skipped"][0]["reason"])
        self.assertEqual(len(w.engine.plan("site", ["a"])["auto"]), 1)   # but you can still run it by hand

    def test_finder_that_refuses_to_start_fails_the_run_only(self):
        self.w = w = World(sites_spec("a", "b"))
        w.fakes["a"].start_reply = (409, {"ok": False, "error": "An update is already running."})
        w.engine.enqueue("selected", ["a", "b"])
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "failed")
        self.assertIn("already running", w.run_of("a")["error"])
        self.assertEqual(w.run_of("b")["status"], "running")

    def test_due_means_not_completed_within_the_chosen_days(self):
        self.w = w = World(sites_spec("fresh", "stale", "never", "held"))
        now = time.time()
        for key, age in (("fresh", 1), ("stale", 5)):
            rid = w.store.add_run(key, "done", "manual")
            w.store.update_run(rid, ended_at=now - age * DAY)
        w.engine.set_hold("held", True)
        plan = w.engine.plan("due", [])
        self.assertEqual(sorted(i["key"] for i in plan["auto"]), ["never", "stale"])
        reasons = {s["key"]: s["reason"] for s in plan["skipped"]}
        self.assertIn("Not due", reasons["fresh"])
        self.assertEqual(reasons["held"], "On hold.")
        w.engine.set_every_days("stale", 10)                       # per site
        self.assertEqual(sorted(i["key"] for i in w.engine.plan("due", [])["auto"]), ["never"])


# ------------------------------------------------------------------------------------------------ pause / resume
class PauseTests(Base):
    def test_pause_then_resume_continues_with_the_same_options(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"], {"a": {"limit": 40, "delay": 3}})
        w.tick()
        w.fakes["a"].emit("[5/40] [new] J - Acme")
        w.tick()
        self.assertEqual(w.row("a")["run"]["progress"], "5 of 40")
        self.assertEqual(w.engine.pause("a")["result"], "stopping")
        self.assertEqual(w.fakes["a"].stop_calls, 1)
        w.tick()
        self.assertEqual(w.row("a")["state"], "stopping")
        w.fakes["a"].complete("Stopped.")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "paused")
        self.assertEqual(w.row("a")["state"], "paused")
        self.assertEqual(w.run_of("a")["new"], 1)
        w.engine.enqueue("resume", ["a"])
        w.tick()
        self.assertEqual(len(w.fakes["a"].start_calls), 2)
        self.assertEqual(w.fakes["a"].start_calls[1]["limit"], 40)
        self.assertEqual(w.fakes["a"].start_calls[1]["delay"], 3)
        hist = w.store.history("a")
        self.assertEqual([h["status"] for h in hist], ["running", "paused"])          # newest first: nothing lost, nothing doubled
        self.assertEqual(hist[0]["resume_of"], hist[1]["id"])

    def test_resuming_an_everything_again_run_switches_to_new_only_and_says_so(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"], {"a": {"mode": "all"}})
        w.tick()
        w.engine.pause("a")
        w.fakes["a"].complete("Stopped.")
        w.tick()
        plan = w.engine.plan("resume", ["a"])
        self.assertEqual(plan["auto"][0]["options"]["mode"], "new")
        self.assertIn("cannot carry on", plan["auto"][0]["note"])

    def test_pause_of_a_queued_site_just_calls_it_off(self):
        self.w = w = World(sites_spec("a", "b"), max_parallel=1)
        w.engine.enqueue("selected", ["a", "b"])
        w.tick()
        self.assertEqual(w.engine.pause("b")["result"], "cancelled")
        w.fakes["a"].complete()
        w.tick()
        self.assertEqual(len(w.fakes["b"].start_calls), 0)
        self.assertEqual(w.run_of("b")["status"], "cancelled")

    def test_pause_everything_holds_the_queue_and_resume_everything_continues(self):
        self.w = w = World(sites_spec("a", "b", "c"), max_parallel=2)
        w.engine.enqueue("selected", ["a", "b", "c"])
        w.tick()
        out = w.engine.pause_all()
        self.assertEqual(sorted(p["key"] for p in out["paused"]), ["a", "b"])
        for k in "ab":
            w.fakes[k].complete("Stopped.")
        w.tick(2)
        self.assertEqual([w.run_of(k)["status"] for k in "abc"], ["paused", "paused", "queued"])
        self.assertEqual(len(w.fakes["c"].start_calls), 0)                    # held: c must not start
        self.assertTrue(w.engine.state()["queue"]["held"])
        res = w.engine.resume_all()
        self.assertEqual(sorted(res["resumed"]), ["a", "b"])
        w.tick()
        started = sum(len(w.fakes[k].start_calls) for k in "abc")
        self.assertEqual(started, 4)                                           # a, b started again, c started once the queue was free
        self.assertFalse(w.engine.state()["queue"]["held"])

    def test_a_held_queue_starts_nothing(self):
        self.w = w = World(sites_spec("a"))
        w.engine.hold_queue(True)
        w.engine.enqueue("site", ["a"])
        w.tick(3)
        self.assertEqual(len(w.fakes["a"].start_calls), 0)
        w.engine.hold_queue(False)
        w.tick()
        self.assertEqual(len(w.fakes["a"].start_calls), 1)

    def test_a_site_on_hold_is_skipped_by_bulk_but_can_be_run_by_hand(self):
        self.w = w = World(sites_spec("a", "b"))
        w.engine.set_hold("a", True)
        self.assertEqual([i["key"] for i in w.engine.plan("selected", ["a", "b"])["auto"]], ["b"])
        self.assertEqual([i["key"] for i in w.engine.plan("site", ["a"])["auto"]], ["a"])
        self.assertEqual(w.row("a")["state"], "on_hold")
        w.engine.set_hold("a", False)
        self.assertEqual(len(w.engine.plan("selected", ["a", "b"])["auto"]), 2)

    def test_a_site_put_on_hold_after_queueing_is_not_started_by_a_bulk_run(self):
        self.w = w = World(sites_spec("a", "b"), max_parallel=1)
        w.engine.enqueue("selected", ["a", "b"])
        w.tick()
        w.engine.set_hold("b", True)
        w.fakes["a"].complete()
        w.tick()
        self.assertEqual(len(w.fakes["b"].start_calls), 0)
        self.assertEqual(w.run_of("b")["status"], "cancelled")


# ------------------------------------------------------------------------------------------------ needs me
class NeedsMeTests(Base):
    def specs(self):
        return [dict(key="auto"), dict(key="chrome", needs="chrome"), dict(key="paste", needs="script"), dict(key="chrome2", needs="chrome")]

    def test_the_plan_separates_by_themselves_from_needs_me(self):
        self.w = w = World(self.specs())
        plan = w.engine.plan("due", [])
        self.assertEqual([i["key"] for i in plan["auto"]], ["auto"])
        self.assertEqual(sorted(i["key"] for i in plan["needs_me"]), ["chrome", "chrome2", "paste"])
        self.assertEqual(plan["needs_me"][0]["why"], "needs a window")

    def test_needs_me_sites_never_start_without_my_say(self):
        self.w = w = World(self.specs())
        res = w.engine.enqueue("due", [], confirm_needs=[])
        self.assertEqual([q["key"] for q in res["queued"]], ["auto"])
        w.tick(3)
        for k in ("chrome", "paste", "chrome2"):
            self.assertEqual(len(w.fakes[k].start_calls), 0)
        # even a queued row slipped in without confirmation is refused when its turn comes
        rid = w.store.add_run("chrome", "queued", "bulk", {}, confirmed=0)
        w.tick()
        self.assertEqual(w.store.run(rid)["status"], "cancelled")
        self.assertEqual(len(w.fakes["chrome"].start_calls), 0)

    def test_confirmed_needs_me_sites_go_one_at_a_time(self):
        self.w = w = World(self.specs())
        res = w.engine.enqueue("selected", ["chrome", "chrome2", "auto"], confirm_needs=["chrome", "chrome2"])
        self.assertEqual(len(res["queued"]), 3)
        w.tick()
        self.assertEqual(len(w.fakes["chrome"].start_calls), 1)
        self.assertEqual(len(w.fakes["chrome2"].start_calls), 0)           # only one thing can ask for me at a time
        self.assertEqual(len(w.fakes["auto"].start_calls), 1)              # the automatic one is not held up
        w.fakes["chrome"].complete()
        w.tick()
        self.assertEqual(len(w.fakes["chrome2"].start_calls), 1)

    def test_waiting_for_a_human_check_and_for_the_pasted_script(self):
        self.w = w = World(self.specs())
        w.engine.enqueue("selected", ["chrome"], confirm_needs=["chrome"])
        w.tick()
        w.fakes["chrome"].emit("Opening Chrome (leave that window open; pass the site's browser check there if it appears).")
        w.tick()
        self.assertEqual(w.row("chrome")["state"], "updating")           # that sentence is only a hint, not a wait
        w.fakes["chrome"].emit("Quick Check is showing: please complete it in the Chrome window. Waiting...")
        w.tick()
        row = w.row("chrome")
        self.assertEqual(row["state"], "waiting")
        self.assertEqual(row["issues"][0]["code"], "waiting_me")
        self.assertEqual(row["issues"][0]["action"], "do the thing")
        self.assertGreaterEqual(row["attention"], 1000)                  # straight to the top
        self.assertEqual(w.engine.state()["sites"][0]["key"], "chrome")
        w.fakes["chrome"].emit("[1/9] [new] J - Acme")
        w.tick()
        self.assertEqual(w.row("chrome")["state"], "updating")
        w.fakes["chrome"].complete()
        # UniHub style: waiting until the browser script is run
        w.engine.enqueue("selected", ["paste"], confirm_needs=["paste"])
        w.tick(2)
        self.assertEqual(w.row("paste")["state"], "waiting")
        w.fakes["paste"].contact()
        w.tick()
        self.assertEqual(w.row("paste")["state"], "updating")


# ------------------------------------------------------------------------------------------------ restarts
class RestartTests(Base):
    def test_a_restarted_server_finds_its_running_update_again_without_starting_another(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].emit("[1/9] [new] J - Acme")
        w.tick()
        run_id = w.run_of("a")["id"]
        engine2 = w.new_engine()                                # the server was restarted
        engine2.recover()
        w.tick()
        self.assertEqual(w.run_of("a")["id"], run_id)
        self.assertEqual(w.run_of("a")["status"], "running")
        self.assertEqual(len(w.fakes["a"].start_calls), 1)       # not started twice
        self.assertEqual(len(w.store.history("a")), 1)           # not recorded twice
        self.assertEqual(w.engine.log("a")["lines"], ["[1/9] [new] J - Acme"])   # the whole log came back from the finder
        w.fakes["a"].emit("[2/9] [new] K - Acme")
        w.fakes["a"].complete("Finished.")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "done")
        self.assertEqual(w.run_of("a")["new"], 2)
        self.assertEqual(len(w.run_of("a")["log"].split("\n")), 2)

    def test_an_update_that_ended_while_the_server_was_down_is_recorded_properly(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].emit("[1/1] [new] J - Acme")
        w.tick()
        w.new_engine().recover()
        w.fakes["a"].complete("Stopped: the site blocked the run (see the log).")
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "blocked")
        self.assertEqual(w.run_of("a")["new"], 1)

    def test_a_finder_that_restarted_shows_cut_off_never_a_stale_updating(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        self.assertEqual(w.row("a")["state"], "updating")
        w.fakes["a"].reset()                                    # the finder restarted and forgot the run
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "interrupted")
        row = w.row("a")
        self.assertEqual(row["state"], "cut_off")
        self.assertIn("restarted", w.run_of("a")["error"])
        self.assertIn("interrupted", [i["code"] for i in row["issues"]])

    def test_server_and_finder_both_restarted(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].reset()
        w.new_engine().recover()
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "interrupted")

    def test_queued_items_wait_after_a_restart_until_i_say_go(self):
        self.w = w = World(sites_spec("a", "b", "c"), max_parallel=1)
        w.engine.enqueue("selected", ["a", "b", "c"])
        w.tick()
        e2 = w.new_engine()
        e2.recover()
        w.fakes["a"].complete()
        w.tick(2)
        self.assertEqual(w.run_of("a")["status"], "done")
        self.assertEqual(len(w.fakes["b"].start_calls), 0)       # nothing started by itself
        st = w.engine.state()["queue"]
        self.assertTrue(st["held"])
        self.assertEqual(st["after_restart"], 2)
        w.engine.hold_queue(False)
        w.tick()
        self.assertEqual(len(w.fakes["b"].start_calls), 1)

    def test_a_finder_that_stops_answering_cuts_the_run_off_after_a_few_tries(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].shutdown()
        w.tick(2)
        self.assertEqual(w.run_of("a")["status"], "running")      # one or two missed answers are forgiven
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "interrupted")
        self.assertIn("stopped answering", w.run_of("a")["error"])

    def test_an_update_started_on_the_finders_own_page_is_picked_up(self):
        self.w = w = World(sites_spec("a"))
        conn = http.client.HTTPConnection("127.0.0.1", w.fakes["a"].port)
        conn.request("POST", "/api/scrape/start", json.dumps({"limit": 5}), {"Content-Type": "application/json"})
        conn.getresponse().read()
        w.tick()
        run = w.run_of("a")
        self.assertEqual((run["trigger"], run["status"]), ("external", "running"))
        self.assertEqual(w.row("a")["state"], "updating")
        w.tick()
        self.assertEqual(len(w.store.history("a")), 1)
        w.fakes["a"].complete()
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "done")


# ------------------------------------------------------------------------------------------------ finder down
class FinderDownTests(Base):
    def test_a_finder_that_is_down_is_reported_with_what_to_do(self):
        self.w = w = World(sites_spec("a"))
        w.fakes["a"].shutdown()
        w.tick()
        row = w.row("a")
        self.assertEqual(row["state"], "finder_down")
        self.assertFalse(row["finder_up"])
        self.assertEqual(row["stored"], 5)                         # still shows what is on disk
        self.assertFalse(row["live"])
        issue = next(i for i in row["issues"] if i["code"] == "finder_down")
        self.assertIn("is not running", issue["text"])
        self.assertIn("Start finder", issue["action"])

    def test_with_no_way_to_start_it_the_run_fails_clearly(self):
        self.w = w = World(sites_spec("a", "b"))
        w.fakes["a"].shutdown()
        w.engine.enqueue("selected", ["a", "b"])
        w.tick()
        self.assertEqual(w.run_of("a")["status"], "failed")
        self.assertIn("cannot start it", w.run_of("a")["error"])
        self.assertEqual(w.run_of("b")["status"], "running")

    def test_a_finder_that_can_be_started_is_started_and_then_used(self):
        calls = []
        self.w = w = World(sites_spec("a"), starter=lambda site: (calls.append(site["key"]), w.fakes["a"].restart_server())[1])
        w.fakes["a"].shutdown()
        w.engine.enqueue("site", ["a"])
        w.tick()
        self.assertEqual(calls, ["a"])
        w.tick()
        self.assertEqual(len(w.fakes["a"].start_calls), 1)
        self.assertEqual(w.run_of("a")["status"], "running")
        self.assertEqual(calls, ["a"])                              # started once only

    def test_a_finder_that_never_comes_up_fails_the_run(self):
        self.w = w = World(sites_spec("a"), starter=lambda site: "started")
        w.fakes["a"].shutdown()
        w.engine.enqueue("site", ["a"])
        with mock.patch.object(engine_mod, "LAUNCH_WAIT", 0.0):
            w.tick()
            w.tick()
        self.assertEqual(w.run_of("a")["status"], "failed")
        self.assertIn("did not answer", w.run_of("a")["error"])


# ------------------------------------------------------------------------------------------------ databases on disk
class DatabaseTests(Base):
    def test_counts_from_a_made_up_database_match_the_hand_count(self):
        self.w = w = World(sites_spec("a", db="ok"))
        d = dbcheck.inspect(w.sites[0]["db"], today=TODAY)
        self.assertEqual(d["state"], "ok")
        self.assertEqual(d["stored"], 5)
        self.assertEqual(d["open"], 4)                       # the 2000-01-01 job is closed
        self.assertEqual(d["missing_description"], 2)        # one _unknown_, one NULL
        self.assertEqual(d["missing_closing"], 3)            # '', NULL, _unknown_
        self.assertEqual(d["missing_apply"], 1)
        self.assertEqual(d["newest_first_seen"], "2025-04-02")
        self.assertEqual(d["null_first_seen"], 2)            # never guessed

    def test_every_kind_of_bad_file_gives_a_plain_answer_not_a_crash(self):
        kinds = {"missing": "missing", "empty": "empty", "garbage": "unreadable", "notable": "no_table"}
        self.w = w = World([dict(key=k, db=k) for k in kinds] + [dict(key="narrow", db="narrow"), dict(key="zero", db="zero")])
        for key, state in kinds.items():
            self.assertEqual(dbcheck.inspect(w.sites[[s["key"] for s in w.sites].index(key)]["db"])["state"], state, key)
        w.tick()
        state = w.engine.state()                                         # the whole page still builds
        rows = {r["key"]: r for r in state["sites"]}
        want = {"missing": "db_missing", "empty": "db_empty", "garbage": "db_unreadable", "notable": "db_no_table", "zero": "db_zero"}
        for key, code in want.items():
            self.assertIn(code, [i["code"] for i in rows[key]["issues"]], key)
        for key in ("missing", "empty", "garbage", "notable"):
            self.assertTrue(rows[key]["issues"][0]["action"])
            self.assertIsNone(rows[key]["stored_disk"])
        self.assertEqual(rows["narrow"]["stored_disk"], 1)                # a jobs table with only two columns still works
        self.assertIsNone(rows["narrow"]["newest"])
        self.assertEqual(w.engine.health_report(fresh=True)["counts"]["problem"] >= 4, True)
        self.assertFalse(os.path.exists(w.sites[0]["db"]))                # looking never created the missing file
        self.assertEqual(os.path.getsize(w.sites[1]["db"]), 0)            # nor changed the empty one

    def test_the_job_database_is_opened_read_only(self):
        self.w = w = World(sites_spec("a"))
        before = (w.sites[0]["db"].stat().st_mtime_ns, w.sites[0]["db"].stat().st_size)
        dbcheck.inspect(w.sites[0]["db"], force=True)
        self.assertEqual(before, (w.sites[0]["db"].stat().st_mtime_ns, w.sites[0]["db"].stat().st_size))
        self.assertEqual([p.name for p in w.sites[0]["dir"].iterdir()], ["a.sqlite"])      # no journal or other file left behind
        import sqlite3
        con = sqlite3.connect(w.sites[0]["db"].as_uri() + "?mode=ro", uri=True)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("DELETE FROM jobs")
        con.close()

    def test_health_sentences_and_next_actions(self):
        self.w = w = World(sites_spec("a"))
        s = w.sites[0]
        folder = s["dir"]
        (folder / "last_full_run.json").write_text(json.dumps({"date": TODAY, "site_total": 100}))
        w.store.note_counts("a", time.time() - 3 * DAY, 120, 100)          # what this page saw three days ago
        w.tick()
        issues = {i["code"]: i for i in w.row("a")["issues"]}
        self.assertIn("96", issues["incomplete"]["text"])                 # 100 listed, 4 open
        self.assertEqual(issues["incomplete"]["level"], "problem")        # 96% missing
        self.assertIn("fell from 120 to 5", issues["count_dropped"]["text"])
        self.assertEqual(issues["count_dropped"]["level"], "problem")
        self.assertIn("open jobs fell from 100 to 4".lower(), issues["open_dropped"]["text"].lower())
        self.assertIn("2 of 5 jobs (40%) have no description", issues["no_description"]["text"])
        self.assertEqual(issues["no_description"]["level"], "warning")
        self.assertNotIn("no_apply", issues)                              # 1 of 5 is under the threshold
        self.assertIn("3 of 5 jobs (60%) have no closing date", issues["no_closing"]["text"])
        row = w.row("a")
        self.assertEqual(row["missing"], 96)
        self.assertEqual(row["full"], {"date": TODAY, "site_total": 100})
        for i in row["issues"]:
            self.assertTrue(i["text"] and i["action"], i)

    def test_gaps_between_updates(self):
        self.w = w = World(sites_spec("a", "b", "c"))
        now = time.time()
        for key, age in (("a", 8), ("b", 20), ("c", 1)):
            rid = w.store.add_run(key, "done", "manual")
            w.store.update_run(rid, ended_at=now - age * DAY)
        w.tick()
        level = lambda k: next(i for i in w.row(k)["issues"] if i["code"] in ("long_gap", "due"))
        self.assertEqual((level("a")["code"], level("a")["level"]), ("long_gap", "warning"))     # 8 days, wanted 3.5
        self.assertEqual((level("b")["code"], level("b")["level"]), ("long_gap", "problem"))     # 20 days
        self.assertNotIn("long_gap", [i["code"] for i in w.row("c")["issues"]])

    def test_a_damaged_last_full_run_file_is_ignored(self):
        self.w = w = World(sites_spec("a"))
        (w.sites[0]["dir"] / "last_full_run.json").write_text('{"date": 5, "site_total": "lots"}')
        self.assertIsNone(dbcheck.last_full_run(w.sites[0]["dir"]))
        (w.sites[0]["dir"] / "last_full_run.json").write_text("not json")
        self.assertIsNone(dbcheck.last_full_run(w.sites[0]["dir"]))
        w.tick()
        self.assertIsNone(w.row("a")["full"])

    def test_check_only_sources_are_checked_but_never_updated(self):
        self.w = w = World([dict(key="a"), dict(key="solo", kind="check-only", db="empty")])
        w.tick()
        row = w.row("solo")
        self.assertEqual(row["state"], "check_only")
        self.assertIn(row["issues"][0]["level"], ("note", "warning"))      # an empty file there is not an alarm
        self.assertEqual(w.engine.plan("selected", ["solo"])["skipped"][0]["reason"], "It has no finder yet (check only).")
        self.assertEqual(w.engine.enqueue("selected", ["solo"])["queued"], [])
        self.assertEqual(w.engine.state()["summary"]["due"], 1)           # only the real site counts as due

    def test_history_survives_a_restart_and_keeps_the_log(self):
        self.w = w = World(sites_spec("a"))
        w.engine.enqueue("site", ["a"])
        w.tick()
        w.fakes["a"].emit("[1/2] [new] J - Acme", "[2/2] [refreshed] K - Acme")
        w.fakes["a"].complete("Finished.")
        w.tick()
        w.new_engine()
        h = w.engine.detail("a")["history"]
        self.assertEqual(len(h), 1)
        self.assertEqual((h[0]["status"], h[0]["new"], h[0]["refreshed"]), ("done", 1, 1))
        self.assertEqual(w.engine.log("a", h[0]["id"])["lines"], ["[1/2] [new] J - Acme", "[2/2] [refreshed] K - Acme"])
        self.assertIsNotNone(h[0]["started_at"])
        self.assertIsNotNone(h[0]["ended_at"])


# ------------------------------------------------------------------------------------------------ the web server
class HttpTests(Base):
    def setUp(self):
        self.w = World([dict(key="a"), dict(key="b", needs="chrome")])
        self.srv = server_mod.create_server(self.w.engine, 0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.good = {"Host": "127.0.0.1:%d" % self.port, "Origin": "http://127.0.0.1:%d" % self.port, "Content-Type": "application/json"}

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        h = dict(self.good if headers is None else headers)
        c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for k, v in h.items():
            c.putheader(k, v)
        data = json.dumps(body).encode() if body is not None else b""
        c.putheader("Content-Length", str(len(data)))
        c.endheaders(data)
        r = c.getresponse()
        raw = r.read()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw

    def test_work_can_only_be_started_from_this_page(self):
        bad = [
            {k: v for k, v in self.good.items() if k != "Origin"},
            dict(self.good, Origin="http://evil.example"),
            dict(self.good, Origin="http://127.0.0.1:1"),
            dict(self.good, Host="evil.example"),
            dict(self.good, **{"Content-Type": "text/plain"}),
        ]
        for headers in bad:
            for path in ("/api/queue", "/api/pause-all", "/api/resume-all", "/api/sites/a/pause", "/api/sites/a/hold", "/api/plan"):
                code, _ = self.call("POST", path, {"sites": ["a"]}, headers)
                self.assertEqual(code, 403, (path, headers))
        self.assertEqual(len(self.w.fakes["a"].start_calls), 0)
        self.assertEqual(self.w.store.history("a"), [])
        self.assertEqual(self.call("GET", "/api/state", None, dict(self.good, Host="evil.example"))[0], 403)
        self.assertEqual(self.call("GET", "/", None, dict(self.good, Host="evil.example"))[0], 403)
        self.assertEqual(self.call("GET", "/api/state")[0], 200)

    def test_pressing_update_twice_or_reloading_never_doubles_a_run(self):
        code, one = self.call("POST", "/api/queue", {"mode": "site", "sites": ["a"]})
        code, two = self.call("POST", "/api/queue", {"mode": "site", "sites": ["a"]})
        self.assertEqual((len(one["queued"]), len(two["queued"])), (1, 0))
        self.w.tick()
        _, st1 = self.call("GET", "/api/state")
        _, st2 = self.call("GET", "/api/state")                           # a page reload is just another GET
        self.assertEqual(len(self.w.fakes["a"].start_calls), 1)
        self.assertEqual(st1["summary"]["updating"], st2["summary"]["updating"])

    def test_needs_me_site_is_not_started_by_the_api_unless_confirmed(self):
        code, res = self.call("POST", "/api/queue", {"mode": "due", "sites": []})
        self.assertEqual([q["key"] for q in res["queued"]], ["a"])
        self.assertTrue(any(s["key"] == "b" for s in res["skipped"]))
        code, plan = self.call("POST", "/api/plan", {"mode": "due", "sites": []})
        self.assertEqual([i["key"] for i in plan["needs_me"]], ["b"])
        code, res = self.call("POST", "/api/queue", {"mode": "selected", "sites": ["b"], "confirm_needs": ["b"]})
        self.assertEqual([q["key"] for q in res["queued"]], ["b"])

    def test_pages_logs_and_health(self):
        code, page = self.call("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(b"Jobs In", page)
        self.assertEqual(self.call("GET", "/../server.py")[0], 404)
        self.assertEqual(self.call("GET", "/%2e%2e/server.py")[0], 404)
        self.assertEqual(self.call("GET", "/api/sites/nope")[0], 404)
        self.assertEqual(self.call("GET", "/api/sites/a")[0], 200)
        code, h = self.call("GET", "/api/health?fresh=1")
        self.assertEqual(code, 200)
        self.assertEqual({s["key"] for s in h["sites"]}, {"a", "b"})
        code, lg = self.call("GET", "/api/sites/a/log")
        self.assertEqual(code, 200)
        self.assertEqual(lg["lines"], [])
        self.assertEqual(self.call("POST", "/api/sites/a/hold", {"on": True})[0], 200)
        self.assertTrue(self.w.store.site_settings("a", 3.5)["on_hold"])
        self.assertEqual(self.call("POST", "/api/sites/a/settings", {"every_days": 99999})[0], 400)

    def test_the_pasted_script_is_fetched_through_the_page(self):
        w2 = World([dict(key="u", needs="script")])
        srv = server_mod.create_server(w2.engine, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]

            def get():
                c = http.client.HTTPConnection("127.0.0.1", port)
                c.request("GET", "/api/sites/u/script", headers={"Host": "127.0.0.1:%d" % port})
                r = c.getresponse()
                return r.status, r.read()
            self.assertEqual(get()[0], 409)                      # no update running yet
            w2.engine.enqueue("site", ["u"], confirm_needs=["u"])
            w2.tick()
            self.assertEqual(get(), (200, b"console.log('fake script')"))
        finally:
            srv.shutdown()
            srv.server_close()
            w2.close()


# ------------------------------------------------------------------------------------------------ rules
class RuleTests(Base):
    def test_only_this_computer_is_ever_contacted(self):
        seen, names = [], []
        real_connect, real_gai = socket.socket.connect, socket.getaddrinfo

        def connect(sock, addr, *a, **k):
            seen.append(addr)
            return real_connect(sock, addr, *a, **k)

        def gai(host, *a, **k):
            names.append(host)
            return real_gai(host, *a, **k)
        self.w = w = World([dict(key="a"), dict(key="b", needs="chrome"), dict(key="c", db="garbage"), dict(key="x", kind="check-only")])
        with mock.patch.object(socket.socket, "connect", connect), mock.patch.object(socket, "getaddrinfo", gai):
            w.engine.enqueue("selected", ["a"])
            w.tick(2)
            w.engine.health_report(fresh=True)
            w.engine.detail("a")
            w.engine.pause("a")
            w.engine.state()
        self.assertTrue(seen)
        self.assertEqual({a[0] for a in seen}, {"127.0.0.1"})
        self.assertTrue(set(names) <= {"127.0.0.1", "localhost"}, names)

    def test_my_code_never_deletes_rows_or_files(self):
        for p in JOBS_IN.glob("*.py"):
            text = p.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?i)\bDELETE\s+FROM\b|\bDROP\s+TABLE\b", p.name)
            self.assertNotRegex(text, r"os\.(remove|unlink|rmdir)\(|shutil\.rmtree|\.unlink\(", p.name)

    def test_runs_on_python_3_9_syntax(self):
        for p in list(JOBS_IN.glob("*.py")) + list(HERE.glob("*.py")):
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p), feature_version=(3, 9))


class RealCatalogueTests(unittest.TestCase):
    """Against the real repo files (reads them, runs nothing)."""

    @classmethod
    def setUpClass(cls):
        cls.sites, cls.starter = catalogue.load_catalogue()
        cls.mod = catalogue.all_sites_module()

    def test_the_sites_come_from_the_all_sites_page_not_from_a_copy(self):
        real = [s for s in self.mod.SITES if s["key"] != "all"]
        mine = [s for s in self.sites if s["kind"] == "finder"]
        self.assertEqual([s["key"] for s in mine], [s["key"] for s in real])
        self.assertEqual([s["port"] for s in mine], [s["port"] for s in real])
        self.assertEqual(len(mine), 16)
        self.assertTrue(callable(self.starter))
        for p in list(JOBS_IN.glob("*.py")) + list((JOBS_IN / "static").glob("*")):
            self.assertIsNone(re.search(r"\b75[0-3]\d\b", p.read_text(encoding="utf-8")), "a finder port is written in %s" % p.name)

    def test_the_combined_all_jobs_entry_is_not_a_site(self):
        self.assertNotIn("all", [s["key"] for s in self.sites])

    def test_sources_without_a_finder_are_listed_as_check_only(self):
        import sources
        mine = {s["source"] for s in self.sites if s["kind"] == "finder"}
        only = {s["source"] for s in self.sites if s["kind"] == "check-only"}
        self.assertEqual(only, set(sources.SOURCES) - mine)
        self.assertEqual(len(only), 12)
        for key in ("totaljobs", "reed", "cvlibrary", "studentjob"):
            self.assertIn(key, only)
        self.assertEqual(len(self.sites), 28)

    def test_every_finder_site_is_described_and_its_options_exist_in_its_finder(self):
        root = catalogue.ROOT / "finders"
        for s in self.sites:
            if s["kind"] != "finder":
                continue
            self.assertNotEqual(s["resume"], "unknown", s["key"])
            src = root / "sites" / (s["key"] + ".py")
            if not src.exists():
                src = root / s["key"] / "server.py"
            text = src.read_text(encoding="utf-8")
            known = set(re.findall(r'body\.get\("(\w+)"', text)) | set(re.findall(r'num\("(\w+)"', text))
            for f in s["fields"]:
                self.assertIn(f["name"], known, "%s: option %s is not read by %s" % (s["key"], f["name"], src.name))

    def test_the_needs_me_flags_match_what_the_finders_say(self):
        by = {s["key"]: s for s in self.sites}
        self.assertEqual({k for k, s in by.items() if s["needs"]}, {"bright", "unihub", "milkround", "civilservice"})
        for k in ("bright", "milkround"):
            self.assertEqual(by[k]["needs"], "chrome")
        self.assertEqual(by["unihub"]["script_path"], "/api/unihub/script")
        text = (catalogue.ROOT / "finders" / "sites" / "milkround.py").read_text(encoding="utf-8")
        self.assertRegex(text, r"NEEDS_CHROME = True")

    def test_the_real_databases_in_the_repo_do_not_break_the_checks(self):
        for s in self.sites:
            if "apply" in s["db"].parts:
                self.fail("the apply folder must not be touched: %s" % s["db"])
            d = dbcheck.inspect(s["db"])
            self.assertIn(d["state"], ("ok", "missing", "empty", "unreadable", "no_table"))


if __name__ == "__main__":
    unittest.main()
