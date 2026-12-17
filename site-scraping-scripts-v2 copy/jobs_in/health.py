"""Turns the facts about one site (all of them read from disk or from the local finder) into plain sentences,
each with the next thing to do. Pure functions: no network, no files, so they are easy to test.
"""
import time

LEVEL_RANK = {"problem": 3, "warning": 2, "note": 1}
LEVEL_SCORE = {"problem": 300, "warning": 100, "note": 10}
DAY = 86400.0
DESC_WARN, DESC_BAD = 0.30, 0.60          # share of jobs with no description
APPLY_WARN = 0.30                         # share with no apply link
CLOSING_NOTE = 0.60                       # share with no closing date (normal for rolling jobs, so only a note)
MISSING_WARN, MISSING_BAD = 0.05, 0.20    # share of the site's own count that we do not have
OPEN_DROP = 0.25                          # fall in open jobs worth a warning
WINDOW_DAYS = 14                          # how far back a drop in counts is still reported
STUCK_SECONDS = 600


def n(x):
    return "{:,}".format(x) if isinstance(x, int) else "?"


def pct(part, whole):
    return "%d%%" % round(100.0 * part / whole) if whole else "0%"


def ago(seconds):
    seconds = max(0, seconds)
    if seconds < 90:
        return "just now"
    if seconds < 3600 * 1.5:
        return "%d minutes ago" % round(seconds / 60)
    if seconds < DAY * 1.5:
        return "%d hours ago" % round(seconds / 3600)
    days = int(seconds // DAY)
    return "%d days ago" % days if days < 60 else "%d weeks ago" % (days // 7)


def date_text(ts):
    return time.strftime("%d %b %Y", time.localtime(ts)) if ts else "never"


def last_update_ts(f):
    """When the data on disk was last written (file time), or None."""
    return f["disk"].get("mtime")


def last_completed_ts(f):
    """The last COMPLETED update: one of ours that ended well, or the date the finder recorded for its last full run."""
    best = None
    run = f.get("last_ok_run")
    if run and run.get("ended_at"):
        best = run["ended_at"]
    full = f.get("full") or {}
    if full.get("date"):
        try:
            ts = time.mktime(time.strptime(full["date"], "%Y-%m-%d")) + DAY - 1      # end of that day
            best = max(best or 0, min(ts, f["now"]))
        except (ValueError, OverflowError):
            pass
    return best


def due_info(f):
    """(is_due, days since last completed update or None)."""
    ts = last_completed_ts(f)
    every = f["settings"]["every_days"]
    if ts is None:
        return True, None
    days = (f["now"] - ts) / DAY
    return days >= every, days


def diagnose(f):
    s, d, fin, now = f["site"], f["disk"], f["finder"], f["now"]
    settings, run, last = f["settings"], f.get("run"), f.get("last_run")
    check_only = s["kind"] == "check-only"
    out = []

    def add(code, level, short, text, action, soften=False):
        if check_only and soften:
            level = "note"
        out.append({"code": code, "level": level, "short": short, "text": text, "action": action})

    # --- what is going on right now
    if run and run["status"] == "waiting_me":
        what = run.get("step") or s["needs_why"] or "it needs you"
        add("waiting_me", "problem", "Waiting for you", "%s is waiting for you: %s" % (s["label"], what.rstrip(".")),
            s["needs_do"] or "Look at the window or tab it asked for, then it carries on by itself.")
    if run and f.get("idle_secs") and f["idle_secs"] > STUCK_SECONDS and run["status"] == "running":
        add("stuck", "warning", "No progress for %d minutes" % (f["idle_secs"] // 60),
            "It says it is updating, but nothing new has appeared in its log for %d minutes." % (f["idle_secs"] // 60),
            "Open the log. If it looks stuck, press Pause and then Resume (stored jobs are skipped).")
    if settings["on_hold"]:
        add("on_hold", "note", "On hold", "This site is on hold: updates for several sites at once leave it out.",
            "Take it off hold when you want it included again.")
    # --- the finder
    if not check_only and not fin["up"]:
        add("finder_down", "warning", "Finder not running",
            "The finder for %s is not running (nothing answers on port %s), so I cannot update it or read its live numbers. "
            "What is on disk is still shown." % (s["label"], s["port"]),
            "Press 'Start finder'. If that does not work, open the all-sites page (finders/all_sites) or its launcher.")

    # --- the database file
    state = d["state"]
    if state == "missing":
        add("db_missing", "problem", "No database file", "There is no database file for %s (looked for %s)." % (s["label"], d["path"]),
            "Run a first update; it creates the file." if not check_only else "Run the source's script by hand to create it.", soften=True)
    elif state == "empty":
        add("db_empty", "problem", "Database file is empty",
            "The database file is 0 bytes, so nothing is stored for %s." % s["label"],
            "Run an update. If you expected jobs here, look in its backups/ folder for the newest copy and restore it by hand; "
            "this page never deletes or replaces files.", soften=True)
    elif state == "unreadable":
        add("db_unreadable", "problem", "Database cannot be read",
            "The database file cannot be read. %s" % d["detail"],
            "Do not update yet. Copy the newest file from its backups/ folder next to it (keep the broken one), then run a health check again.")
    elif state == "no_table":
        add("db_no_table", "problem", "Database has no jobs table",
            "The file opens but has no 'jobs' table, so it holds no jobs.",
            "Run an update (the scraper creates the table). If this file should have had jobs, restore a copy from backups/.", soften=True)
    else:
        if d["stored"] == 0:
            add("db_zero", "warning", "No jobs stored yet", "The database is there but holds no jobs yet.",
                "Run an update." if not check_only else "Run the source's script by hand.", soften=True)

    # --- counts that dropped (compared with what this page saw in the last two weeks)
    peaks = f.get("peaks") or {}
    if state == "ok":
        stored_now = d["stored"]          # drops are judged on the file itself, the same numbers that were remembered
        p = peaks.get("stored")
        if p and stored_now is not None and stored_now < p[0]:
            add("count_dropped", "problem", "Stored jobs fell %s → %s" % (n(p[0]), n(stored_now)),
                "Stored jobs fell from %s to %s since %s. Scrapers only add or refresh jobs, so something was overwritten, restored or "
                "damaged." % (n(p[0]), n(stored_now), date_text(p[1])),
                "Do not update until you know why. Compare with the newest file in its backups/ folder; restore by hand if the backup is bigger.")
        po = peaks.get("open")
        open_now = d["open"]
        if po and open_now is not None and po[0] > 0 and open_now < po[0] * (1 - OPEN_DROP):
            add("open_dropped", "warning", "Open jobs fell %s → %s" % (n(po[0]), n(open_now)),
                "Open jobs fell from %s to %s since %s. That is normal straight after a full update that closed expired jobs, "
                "otherwise it deserves a look." % (n(po[0]), n(open_now), date_text(po[1])),
                "Look at the last update's log. If it did not finish a full run, run it again.")

    # --- gaps
    due, days = due_info(f)
    every = settings["every_days"]
    if not check_only and not run:
        if days is None:
            add("never_completed", "warning", "No completed update on record",
                "I have no record of a completed update for %s (none run from here, and no full-run date saved by the finder)." % s["label"],
                "Run an update.")
        elif days >= every * 4:
            add("long_gap", "problem", "Not updated for %d days" % days,
                "The last completed update was %d days ago; you asked for one about every %s days." % (days, ("%g" % every)),
                "Run an update now.")
        elif days >= every * 2:
            add("long_gap", "warning", "Last full update %d days ago" % days,
                "The last completed update was %d days ago; you asked for one about every %s days." % (days, ("%g" % every)),
                "Run an update.")
        elif due:
            add("due", "note", "Due for an update", "It is due: the last completed update was %d days ago (every %s days)." % (days, "%g" % every),
                "Include it in 'Update what is due'.")
    elif check_only and state == "ok" and d.get("mtime") and (now - d["mtime"]) / DAY > 30:
        add("stale_file", "note", "File not written for %d days" % ((now - d["mtime"]) / DAY),
            "The database file was last written %s." % ago(now - d["mtime"]), "Run its script by hand if you want it fresher.")

    # --- how complete is it: stored versus the site's own count
    full = f.get("full")
    open_now = (fin.get("open") if fin.get("up") and fin.get("open") is not None else d.get("open")) if state == "ok" else None
    if state == "ok" and full and full.get("site_total") is not None and open_now is not None:
        total = full["site_total"]
        miss = total - open_now
        if total > 0 and miss > 0 and miss / float(total) >= MISSING_WARN:
            share = miss / float(total)
            when = full.get("date") or "the last full update"
            add("incomplete", "problem" if share >= MISSING_BAD else "warning", "%s of the site's %s missing" % (n(miss), n(total)),
                "At its last full update (%s) the site listed %s jobs; you have %s open, so about %s (%s) are missing."
                % (when, n(total), n(open_now), n(miss), pct(miss, total)),
                "Run an update (new jobs only is enough: it adds the missing ones)." if not check_only else "Run its script by hand.",
                soften=True)
    elif state == "ok" and not full and not check_only and d["stored"]:
        if not s["records_site_total"]:
            add("no_total", "note", "Site's own count not recorded",
                "This finder does not record the site's own job count, so I cannot say how complete the list is.",
                "Compare with the number on the site by eye now and then.")
        else:
            add("no_total", "note", "No full update recorded",
                "No full update has been recorded for %s, so I cannot say how complete it is." % s["label"],
                "Run an update with nothing ticked under 'Only these' and no limit; that counts as a full update.")

    # --- quality of what is stored
    if state == "ok" and d["stored"]:
        tot = d["stored"]
        md, mc, ma = d["missing_description"], d["missing_closing"], d["missing_apply"]
        hint = (" " + s["details_hint"]) if s.get("details_hint") else ""
        if md is not None and md / float(tot) >= DESC_WARN:
            add("no_description", "problem" if md / float(tot) >= DESC_BAD else "warning", "%s have no description" % pct(md, tot),
                "%s of %s jobs (%s) have no description." % (n(md), n(tot), pct(md, tot)),
                "Run an update; many scrapers fill descriptions on a later pass." + hint, soften=True)
        if ma is not None and ma / float(tot) >= APPLY_WARN:
            add("no_apply", "warning", "%s have no apply link" % pct(ma, tot),
                "%s of %s jobs (%s) have no apply link." % (n(ma), n(tot), pct(ma, tot)),
                "Check the scraper still finds the link on the site's job pages.", soften=True)
        if mc is not None and mc / float(tot) >= CLOSING_NOTE:
            add("no_closing", "note", "%s have no closing date" % pct(mc, tot),
                "%s of %s jobs (%s) have no closing date. That is normal for sites with rolling jobs, but then expired ones never show as closed." % (n(mc), n(tot), pct(mc, tot)),
                "Nothing, unless this changed recently.")

    # --- how the last update ended
    if not run and last:
        st = last["status"]
        when = ago(now - (last.get("ended_at") or now))
        err = last.get("error") or last.get("result") or ""
        if st == "failed":
            add("last_failed", "problem", "Last update failed", "The last update failed %s: %s" % (when, err or "no reason given."),
                "Open the log, fix or wait out the cause, then run again; stored jobs are skipped, so nothing is repeated.")
        elif st == "blocked":
            add("blocked", "problem", "Blocked by the site",
                "The site blocked the last update %s. Trying again straight away usually makes it worse." % when,
                ("Wait a few hours, then run it again with a longer pause between requests. %s" % s["needs_do"]).strip()
                if s["needs"] else "Wait a few hours, then run it again with a longer pause between requests, or open the site in your own browser to see whether it is reachable.")
        elif st == "interrupted":
            add("interrupted", "warning", "Last update was cut off",
                "The last update was cut off %s (%s)." % (when, last.get("error") or "the finder or this page's server stopped"),
                "Resume it: it picks up from the jobs already stored." if s["resume"] != "no" else
                "Run it again. Note: this scraper repeats the list from the start (%s)" % s["resume_note"])
        elif st == "partial":
            add("partial", "warning", "Some jobs failed last time",
                "The last update finished %s but some jobs could not be read." % when, "Run it again to retry those jobs.")
        elif st == "paused":
            add("paused", "note", "Paused part-way", "An update was paused %s (%s new so far)." % (when, last.get("new", 0)),
                "Resume it. %s" % s["resume_note"])
    err_line = f.get("log_error")
    if err_line and not run and not (last and last["status"] in ("failed", "blocked")):
        add("log_error", "note", "Error in the last log", 'The last log mentions a problem: "%s"' % err_line, "Open the log to see the lines around it.")
    elif err_line and last and last["status"] in ("failed", "blocked") and not run and err_line not in (last.get("error") or ""):
        for i in out:
            if i["code"] in ("last_failed", "blocked"):
                i["text"] += ' Last error in the log: "%s"' % err_line

    out.sort(key=lambda i: -LEVEL_RANK[i["level"]])
    return out


def attention(issues, run):
    """(score, why): how high this site sits in the list and the one-line reason."""
    if not issues:
        return 0, ""
    score = LEVEL_SCORE[issues[0]["level"]] + 5 * (len(issues) - 1)
    if any(i["code"] == "waiting_me" for i in issues):
        score += 1000
    if run and run["status"] in ("running", "stopping"):
        score = max(0, score - 250) if not any(i["level"] == "problem" for i in issues) else score
    top = issues[0]["short"]
    more = len([i for i in issues if i["level"] != "note"]) - 1
    return score, top + (" (and %d more)" % more if more > 0 and issues[0]["level"] != "note" else "")
