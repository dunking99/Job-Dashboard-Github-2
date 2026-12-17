"""The page-by-page flow the lab is testing. Each function is one button. None of them presses Next, Submit or Apply.

  scan_page   read every box on the open tab into a clean list (nothing typed)
  script_fill the real engine.fill_page in "script" mode: stored answers and rules only, no AI
  ask_ai      send only the boxes the script left empty to the AI (lab_ai) and check the reply
  apply_ai    type the checked answers into the page with the real engine.fill_field

The state of the last run is in STATE, so the page can show each step. Playwright is opened and closed inside each
call (the page keeps its own tags on the boxes, and every step rescans and matches by field + label).
"""
import contextlib
import io
import json
import re
import sqlite3
import sys
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "apply"))
import apply                        # noqa: E402  the real one
import fillers                      # noqa: E402
from fillers import engine          # noqa: E402
from playwright.sync_api import sync_playwright   # noqa: E402

import lab_ai                       # noqa: E402

LOCK = threading.Lock()
STATE = {"url": "", "title": "", "platform": "", "fields": [], "left": [], "message": "", "raw": "", "answers": {},
         "applied": {}, "log": "", "error": ""}
# Left blank on purpose: never sent to the AI (files, signatures, declarations, cover letters)
NOT_FOR_AI = ("Declaration", "Cover letter")


def busy():
    return LOCK.locked()


@contextlib.contextmanager
def tab():
    """The newest tab of the apply Chrome (the one 'Open a link' made), as a Playwright page."""
    apply.ensure_apply_chrome()
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(apply.CDP)
        # Chrome's own list puts the tab used most recently first; Playwright's order is not by recency
        with urllib.request.urlopen(apply.CDP + "/json", timeout=5) as r:
            top = next((t["url"] for t in json.load(r) if t["type"] == "page" and t["url"] != "about:blank"), None)
        pages = [pg for pg in browser.contexts[0].pages if pg.url == top]
        if not pages:
            raise RuntimeError("No page is open in the apply Chrome. Use 'Open a link' first.")
        page = pages[-1]
        page.set_default_timeout(8000)
        yield page


class Guess:
    """The platform module, except that search-and-select boxes are not filled by the script. Its hook fuzzy-matches the
    stored answer and can pick a wrong item (it picked 'Catho' for 'Online job board'); the AI chooses from the real list."""
    def __init__(self, mod):
        self.mod = mod

    def __getattr__(self, name):
        return getattr(self.mod, name)

    def fill_hook(self, page, f, ctx):
        if is_search(f):
            return False
        hook = getattr(self.mod, "fill_hook", None)
        return hook(page, f, ctx) if hook else None


def make_ctx(page):
    """Same shape apply.fill_one builds for a bare link: an in-memory copy of the saved answers, nothing recorded."""
    c = sqlite3.connect(":memory:")
    c.executescript("CREATE TABLE questions(key, pos, field, label, kind, required, options, word_limit, PRIMARY KEY(key, field));"
                    "CREATE TABLE jobs(key, read_at, state); CREATE TABLE answers(scope, qtext, answer, saved_at);")
    real = apply.db()
    for r in real.execute("select scope, qtext, answer, saved_at from answers"):
        c.execute("insert into answers values(?,?,?,?)", r)
    real.close()
    name = apply.platform_of(page.url)
    mod = Guess(fillers.get(name) or SimpleNamespace(NAME=name or "(no platform matched)"))   # fill_page only asks the module for optional hooks
    opts = SimpleNamespace(watch=False, test=False, cont=False, create_account=False, wait=30, max_pages=1, screenshot=False)
    return {"c": c, "me": apply.load_me(), "key": "", "comp": "", "mod": mod, "opts": opts, "test": False,
            "page": page, "platform": getattr(mod, "NAME", name), "tenant": engine.tenant_of(page.url)}


def is_search(f):
    """Workday's search-and-select boxes: they list as text, but only a picked item counts as an answer.
    Found by their container, because the box loses its 'searchBox' marker once something is picked."""
    if f["kind"] != "text":
        return False
    try:
        return engine.el(f).evaluate("e => !!e.closest('[data-automation-id=multiSelectContainer]')")
    except Exception:
        return False


def chosen(f):
    try:
        return engine.el(f).evaluate("""e => { const c = e.closest('[data-automation-id=multiSelectContainer]') || e.parentElement;
            return [...c.querySelectorAll('[data-automation-id=selectedItem]')].map(x => x.innerText.split(',')[0].trim()).join('; '); }""")
    except Exception:
        return ""


def listed(page):
    """The boxes a person would answer: the engine's own scan, minus what the engine itself skips."""
    out = []
    boxes = engine.scan(page)
    combos = {x["field"] for x in boxes if x["kind"] == "combo"} | {x["label"] for x in boxes if x["kind"] == "combo"}
    for f in boxes:
        text = f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", "")
        if f["label"] == "languageSelectorButton" or engine.is_sensitive(f) or engine.SKIP_RE.search(text) or f["kind"] == "file":
            continue
        if f["kind"] == "text" and (f["field"] in combos or f["label"] in combos):    # hidden box under a dropdown
            continue
        if is_search(f):
            f["search"] = True
            f["value"] = chosen(f)               # the typed search text is not a choice
        out.append(f)
    return out


PLACEHOLDER = re.compile(r"^(select one|select|choose|please select)$", re.I)


def shown(page):
    """Text of every option element visible right now, in order, without repeats."""
    loc = engine.visible_options(page)
    out = []
    for i in range(loc.count() if loc else 0):
        t = " ".join(loc.nth(i).inner_text().split())
        if t and t not in out:
            out.append(t)
    return out


def with_options(page, boxes):
    """Workday-style drop-downs only put their choices on the page once opened. For each EMPTY one with no choices known:
    click it, read what is offered, press Escape. Nothing is picked; boxes that already hold a value are left alone
    (a long list such as Country is only partly drawn, so reading it would give a wrong, short list)."""
    for f in boxes:
        if f["kind"] not in ("listbox", "text") or (f["kind"] == "text" and not f.get("search")) or f.get("opts") or f.get("value"):
            continue
        try:
            if f.get("search"):
                engine.el(f).fill("")                  # typed text left by the script would filter the list to nothing
            before = shown(page)                       # options already on the page (chips, other widgets) are not this list
            engine.el(f).click()
            page.wait_for_timeout(800)
            seen = [t for t in shown(page) if t not in before and not PLACEHOLDER.match(t)]
            f["opts"] = seen
            if f.get("search") and seen:
                f["kind"] = "listbox"                # to the AI it is a Dropdown: pick one of these
            print(f"  read {len(seen)} choices for: {f['label'][:60]}")
        except Exception as ex:
            print(f"  !  could not read the choices for {f['label'][:60]}: {type(ex).__name__}")
        finally:
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(300)
            except Exception:
                pass
    return boxes


def row(n, f):
    return {"n": n, "label": f["label"] or f["name"], "kind": f["kind"], "opts": f.get("opts") or [], "req": bool(f["req"]),
            "field": f["field"], "value": f.get("value") or "", "search": bool(f.get("search"))}


def same(f, item):
    return f["field"] == item["field"] and (f["label"] or f["name"]) == item["label"]


def pick_in_search(page, f, text):
    """Open a search-and-select box and click the option with exactly this text. True if it is then shown as chosen."""
    box = engine.el(f)
    box.fill("")
    box.click()
    page.wait_for_timeout(1000)
    loc = engine.visible_options(page)
    for i in range(loc.count() if loc else 0):
        if " ".join(loc.nth(i).inner_text().split()) == text:
            loc.nth(i).click()
            page.wait_for_timeout(1200)
            return bool(chosen(f))
    page.keyboard.press("Escape")
    return False


def logged(fn):
    """Run one step under the lock with its prints captured; keeps errors for the page instead of crashing the server."""
    def wrapper(*a, **kw):
        if not LOCK.acquire(blocking=False):
            return "Another step is still running."
        buf = io.StringIO()
        try:
            STATE["error"] = ""
            with contextlib.redirect_stdout(buf):
                fn(*a, **kw)
        except Exception as ex:
            STATE["error"] = f"{type(ex).__name__}: {str(ex)[:300]}"
        finally:
            STATE["log"] = buf.getvalue()
            LOCK.release()
        return STATE["error"]
    return wrapper


def remember(page):
    STATE["url"] = page.url
    try:
        STATE["title"] = page.title()
    except Exception:
        STATE["title"] = ""
    STATE["platform"] = apply.platform_of(page.url) or "(none matched: generic)"


@logged
def scan_page():
    with tab() as page:
        remember(page)
        STATE["fields"] = [row(i + 1, f) for i, f in enumerate(with_options(page, listed(page)))]
        STATE["left"], STATE["message"], STATE["raw"], STATE["answers"], STATE["applied"] = [], "", "", {}, {}


@logged
def start_app():
    """The platform's own start step (Workday: Apply, then Apply Manually). Gets from the advert to the form; sends nothing."""
    with tab() as page:
        remember(page)
        ctx = make_ctx(page)
        start = getattr(ctx["mod"], "start", None)
        if not start:
            raise RuntimeError(f"{ctx['platform']} has no start step: open the form page itself.")
        start(page, ctx)
        page = ctx.get("page", page)
        remember(page)
        for _ in range(10):                          # the form can take a few seconds to draw after the click
            if listed(page):
                break
            page.wait_for_timeout(1000)
        STATE["fields"] = [row(i + 1, f) for i, f in enumerate(listed(page))]
        STATE["left"], STATE["message"], STATE["raw"], STATE["answers"], STATE["applied"] = [], "", "", {}, {}


@logged
def script_fill():
    with tab() as page:
        remember(page)
        ctx = make_ctx(page)
        engine.ANSWER_MODE.set("script")
        engine.fill_page(page, ctx)
        page.wait_for_timeout(2000)      # Workday shows typed values a moment late: the engine can read them back as empty
        after = with_options(page, listed(page))
        STATE["fields"] = [row(i + 1, f) for i, f in enumerate(after)]
        never = {(x["field"], x["question"]) for x in ctx.get("left_items", []) if x["why"].startswith(NOT_FOR_AI)}
        left = [f for f in after if not f["value"] and (f["field"], f["label"] or f["name"]) not in never]   # judged by the page now
        STATE["left"] = [row(i + 1, f) for i, f in enumerate(left)]       # numbered afresh: this is the AI's list
        STATE["message"], STATE["raw"], STATE["answers"], STATE["applied"] = "", "", {}, {}


@logged
def ask_ai():
    if not STATE["left"]:
        raise RuntimeError("Nothing left to ask: run 'Script fill' first (or the script filled everything).")
    got = lab_ai.ask(STATE["left"], job=" at ".join(x for x in (STATE["title"],) if x))
    STATE["message"], STATE["raw"], STATE["answers"], STATE["applied"] = got["message"], got["raw"], got["answers"], {}


@logged
def apply_ai():
    todo = {n: a for n, (a, why) in STATE["answers"].items() if a is not None}
    if not todo:
        raise RuntimeError("No usable AI answers to type in.")
    with tab() as page:
        remember(page)
        me = apply.load_me()
        boxes = listed(page)
        for item in STATE["left"]:
            ans = todo.get(str(item["n"]))
            if ans is None:
                continue
            f = next((b for b in boxes if same(b, item)), None)
            if f is None:
                STATE["applied"][str(item["n"])] = "box not found on the page now"
                continue
            f = engine.retag(page, f)
            value = "; ".join(ans) if isinstance(ans, list) else ans
            try:
                ok = pick_in_search(page, f, value) if item.get("search") else engine.fill_field(page, f, value, me)
            except Exception as ex:
                ok = False
                print(f"  !  {item['label'][:60]}: {type(ex).__name__}: {str(ex)[:120]}")
            page.wait_for_timeout(800)               # Workday shows a ticked / typed value a moment late
            got = (chosen(f) if item.get("search") else engine.read_box_value(page, f)) if ok else ""
            STATE["applied"][str(item["n"])] = f"typed: {got[:60]}" if ok and got else "could not type it"
        STATE["fields"] = [row(i + 1, f) for i, f in enumerate(listed(page))]
