"""
=====================================================================
PIECE 4.9  -  CHAPTER 4: Applying and tracking
REQUIREMENT: make a calendar file from deadlines and next steps
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python make_ics.py --demo     |     python make_ics.py --selftest
             python make_ics.py --write deadlines.ics
Depends on: nothing
=====================================================================
"""

import argparse
import datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO_FILE = HERE / "deadlines.ics"

CRLF = "\r\n"


def escape(text):
    """RFC 5545 text escaping: backslash, semicolon, comma, newline."""
    out = (text or "").replace("\\", "\\\\")
    out = out.replace("\r\n", "\n").replace("\r", "\n")
    out = out.replace("\n", "\\n")
    out = out.replace(";", r"\;").replace(",", r"\,")
    return out


def fold_line(line):
    """Fold one content line at 75 octets, as RFC 5545 asks."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts = []
    used = 0
    current = ""
    for ch in line:
        size = len(ch.encode("utf-8"))
        limit = 75 if not parts else 74   # continuation lines carry a leading space
        if used + size > limit:
            parts.append(current)
            current = ""
            used = 0
        current += ch
        used += size
    parts.append(current)
    return CRLF.join((" " + p if i > 0 else p) for i, p in enumerate(parts))


def _uid(event):
    """Stable id so re-importing does not create duplicates."""
    if event.get("uid"):
        return event["uid"]
    key = (event.get("id", "") + "-" + event.get("type", "deadline")).strip("-")
    return key + "@jobfinder.invalid"


def build_ics(events):
    """events: list of dicts with id, type, summary, description, date or start/end."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//jobfinder//chapter 4 piece 4.9//EN", "CALSCALE:GREGORIAN"]
    stamp = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    for event in events:
        # an event with no date at all cannot go in a calendar, so it is left out
        if not event.get("start") and not event.get("date"):
            continue
        lines.append("BEGIN:VEVENT")
        lines.append("UID:" + _uid(event))
        lines.append("DTSTAMP:" + stamp)
        summary = event.get("summary") or "_unknown_"
        lines.append("SUMMARY:" + escape(summary))
        if event.get("description"):
            lines.append("DESCRIPTION:" + escape(event["description"]))
        if event.get("start"):
            # a timed event: floating local time, no time zone on purpose
            lines.append("DTSTART:" + event["start"].replace("-", "").replace(":", ""))
            lines.append("DTEND:" + (event.get("end") or event["start"]).replace("-", "").replace(":", ""))
            trigger = "-PT1H"
        else:
            date_text = event.get("date") or ""
            lines.append("DTSTART;VALUE=DATE:" + date_text.replace("-", ""))
            lines.append("DTEND;VALUE=DATE:"
                         + (dt.date.fromisoformat(date_text) + dt.timedelta(days=1)).isoformat().replace("-", ""))
            trigger = "-P2D"
        lines.append("BEGIN:VALARM")
        lines.append("ACTION:DISPLAY")
        lines.append("DESCRIPTION:" + escape(summary))
        lines.append("TRIGGER:" + trigger)
        lines.append("END:VALARM")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")

    out = []
    for line in lines:
        out.append(fold_line(line))
    return CRLF.join(out) + CRLF


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.9 - make a calendar file.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--write", default="")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    demo_events = [
        {"id": "m-1", "type": "deadline", "summary": "Deadline: Example Bank - Graduate Analyst",
         "description": "Example Bank\nGraduate Analyst\nhttps://example.invalid/1",
         "date": "2026-04-02"},
        {"id": "m-2", "type": "deadline", "summary": "Deadline: Example Council - Policy Graduate",
         "description": "Example Council, Policy Graduate, https://example.invalid/2",
         "date": "2026-03-12"},
        {"id": "a-1", "type": "interview", "summary": "Interview: Example Institute",
         "description": "First round; bring nothing",
         "start": "2026-03-19T10:00:00", "end": "2026-03-19T11:00:00"},
    ]

    if args.demo:
        text = build_ics(demo_events)
        if DEMO_FILE.exists():
            DEMO_FILE.unlink()
        DEMO_FILE.write_bytes(text.encode("utf-8"))
        print("PIECE 4.9 --demo")
        print("Wrote " + str(len(demo_events)) + " events to: " + str(DEMO_FILE))
        print("First lines:")
        for line in text.split(CRLF)[:8]:
            print("  " + line)
        return

    if args.selftest:
        assert escape("a,b;c\nd") == "a\\,b\\;c\\nd"
        assert escape("back\\slash") == "back\\\\slash"
        assert escape("plain") == "plain"
        assert escape("") == ""

        long_line = "DESCRIPTION:" + "x" * 200
        folded = fold_line(long_line)
        assert CRLF in folded
        for part in folded.split(CRLF):
            assert len(part.encode("utf-8")) <= 75, part
        assert fold_line("SUMMARY:short") == "SUMMARY:short"

        ev = {"id": "m-1", "type": "deadline", "summary": "Deadline", "date": "2026-04-02"}
        assert _uid(ev) == "m-1-deadline@jobfinder.invalid"
        assert _uid(ev) == _uid(ev), "the same input must give the same UID"
        assert _uid({"uid": "fixed"}) == "fixed"

        text = build_ics([ev])
        assert text.startswith("BEGIN:VCALENDAR" + CRLF)
        assert "VERSION:2.0" in text
        assert "CALSCALE:GREGORIAN" in text
        assert "DTSTART;VALUE=DATE:20260402" in text
        assert "DTEND;VALUE=DATE:20260403" in text
        assert "TRIGGER:-P2D" in text
        assert text.rstrip(CRLF).endswith("END:VCALENDAR")

        timed = build_ics([{"id": "a1", "type": "interview", "summary": "Chat",
                            "start": "2026-03-19T10:00:00", "end": "2026-03-19T11:00:00"}])
        assert "DTSTART:20260319T100000" in timed
        assert "TRIGGER:-PT1H" in timed
        assert "VALUE=DATE" not in timed

        empty = build_ics([])
        assert "BEGIN:VCALENDAR" in empty and "END:VCALENDAR" in empty
        assert "BEGIN:VEVENT" not in empty

        many = build_ics([ev, ev])
        assert many.count("BEGIN:VEVENT") == 2

        desc = build_ics([{"id": "x", "type": "deadline", "summary": "A, B; C",
                           "description": "line1\nline2", "date": "2026-01-01"}])
        assert "A\\, B\\; C" in desc
        assert "line1\\nline2" in desc

        utf = fold_line("DESCRIPTION:" + "\u00e9" * 90)
        for part in utf.split(CRLF):
            assert len(part.encode("utf-8")) <= 75
        assert build_ics([{"id": "y", "type": "deadline", "summary": "T", "date": ""}]) is not None
        print("SELFTEST PASSED")
        return

    if not args.write:
        parser.print_help()
        print("")
        print("Example:  python make_ics.py --write deadlines.ics")
        return

    out = Path(args.write)
    if out.exists() and not args.overwrite:
        print("Refusing to overwrite " + str(out) + ". Use --overwrite if that is what you want.")
        return
    out.write_bytes(build_ics(demo_events).encode("utf-8"))
    print("Wrote " + str(out) + " (" + str(len(demo_events)) + " events).")


if __name__ == "__main__":
    main()
