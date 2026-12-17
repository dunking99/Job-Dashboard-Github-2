"""Employer page for the lab and for Employer Dossiers: open roles (copies grouped), applications, what was sent, notes and scheme dates."""
import sqlite3
import urllib.parse

from . import core, dupes, sent

e = core.esc


def panel(name, open_roles=None):
    """HTML. open_roles: optional [{key,title,location}] from the caller (the dossiers app knows its own jobs)."""
    ck = core.company_key(name)
    out = [f"<h1>{e(name)}</h1>"]
    mine = sent.for_company(name)
    out.append(f"<div class='card'><h2>My applications ({len(mine)})</h2>")
    if mine:
        out.append("<table class='t'>" + "".join(f"<tr><td>{e(r['sent_at'][:10])}</td><td><a href='/lab/sent/view?id={r['id']}'>{e(r['title'])}</a></td><td>{e(r['status'])}</td></tr>" for r in mine) + "</table>")
    else:
        out.append("<span class='muted small'>None yet.</span>")
    out.append("</div>")
    roles = list(open_roles or [])
    if roles:
        m, g = dupes.marks()
        seen, rows = set(), []
        for r in roles:
            gid = m.get(r["key"])
            if gid and gid in seen:
                continue
            seen.add(gid) if gid else None
            rows.append((r, len(g.get(gid, [])) if gid else 1))
        out.append(f"<div class='card'><h2>Open roles ({len(rows)}, copies grouped)</h2><table class='t'>" + "".join(
            f"<tr><td><a href='/job?key={urllib.parse.quote(r['key'], safe='')}'>{e(r['title'])}</a></td><td>{e(r.get('location', ''))}</td><td class='small muted'>{('on ' + str(n) + ' sites') if n > 1 else ''}</td></tr>" for r, n in rows[:40]) + "</table></div>")
    return "".join(out)
