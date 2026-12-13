"""Command line for Graduate Scheme Radar.

    python radar.py check            look for new adverts and print what is new (schedule this daily)
    python radar.py check --notify   ... and send a macOS notification (osascript)
    python radar.py alerts           print the current alerts
    python radar.py ics --out my.ics write the calendar file
    python radar.py serve            start the web page (same as server.py)
"""
import argparse
import datetime as dt
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import radarcore as rc  # noqa: E402


def _args():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="use PATH/site-scraping-scripts instead of the real project (for testing)")
    common.add_argument("--data", help="path of the radar's own database file")
    common.add_argument("--today", help="pretend today is YYYY-MM-DD (testing)")
    ap = argparse.ArgumentParser(prog="radar.py", description="Graduate Scheme Radar")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("check", parents=[common], help="look for new adverts")
    c.add_argument("--full", action="store_true", help="re-read every database from the start")
    c.add_argument("--notify", action="store_true", help="macOS notification for new alerts")
    c.add_argument("--quiet", action="store_true", help="print only a one-line summary")
    sub.add_parser("alerts", parents=[common], help="print current alerts")
    i = sub.add_parser("ics", parents=[common], help="write the calendar file")
    i.add_argument("--out", default="graduate-scheme-radar.ics")
    sub.add_parser("serve", parents=[common], help="start the web page")
    return ap


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    ap = _args()
    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        return 0
    if getattr(a, "today", None):
        rc.set_today(dt.date.fromisoformat(a.today))
    if a.cmd == "serve":
        import server
        argv = []
        for k in ("root", "data", "today"):
            if getattr(a, k, None):
                argv += ["--" + k, getattr(a, k)]
        return server.main(argv)
    app = rc.make_app(a.root, a.data)
    if a.cmd == "check":
        res = rc.run_check(app, full=a.full, notify=a.notify)
        if res["note"]:
            print(res["note"])
        for s in res["sources"]:
            extra = "" if s["status"] == "ok" else "  (%s)" % s["status"]
            print("  %-26s %-14s read %7d rows%s" % (s["label"], s["mode"] or "-", s["scanned"], extra))
        missing = [s["label"] for s in app.sources if not os.path.isfile(s["path"] or "")]
        if missing:
            print("  not found: " + ", ".join(missing))
        print("Checked in %.1fs. %d new possible match%s." % (res["elapsed"], res["new_count"], "" if res["new_count"] == 1 else "es"))
        if not a.quiet:
            for n in res["new"][:25]:
                print("   NEW  [%s] %s - %s (%s)" % (n["label"], n["title"], n["company"], n["grp"]))
            if res["new_count"] > 25:
                print("   ... and %d more (open the web page to review them)" % (res["new_count"] - 25))
            for al in rc.alerts_payload(app)["alerts"]:
                tag = " (estimate)" if al["estimate"] else ""
                print("   ALERT %s%s - %s" % (al["title"], tag, al["detail"]))
        if res.get("notified"):
            print("Sent a notification for %d alert(s)." % res["notified"])
        return 0
    if a.cmd == "alerts":
        al = rc.alerts_payload(app)["alerts"]
        if not al:
            print("No alerts today.")
        for x in al:
            print("%-8s %s%s - %s" % (x["level"].upper(), x["title"], " (estimate)" if x["estimate"] else "", x["detail"]))
        return 0
    if a.cmd == "ics":
        own = app.db()
        try:
            text = rc.build_ics(own)
        finally:
            own.close()
        with open(a.out, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        print("Wrote %s (%d events)" % (a.out, text.count("BEGIN:VEVENT")))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
