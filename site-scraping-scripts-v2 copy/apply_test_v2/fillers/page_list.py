"""v2, step 2: read the whole page into one clean list BEFORE anything is filled.

For every box on the page: its question, what kind of box it is, whether it is required, what it holds now, and every
choice it offers. Workday-style drop-downs only put their choices on the page once opened, so each is opened, read
(scrolling a long list to the end) and closed again. Nothing is ever picked or typed.
A two-level list (a search box whose entries open a smaller list of their own) is read level by level into a tree.

scrape(page, step) returns the list and saves it as JSON in page_lists/.
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path

from . import engine

OUT = Path(__file__).resolve().parent.parent / "page_lists"
PLACEHOLDER = re.compile(r"^(select one|select|choose|please select|--.*)$", re.I)
UTILITY = re.compile(r"SelectorButton|utilityMenu|hammyMenu", re.I)         # language / settings / menu buttons, not questions
MAX_DEPTH = 3            # levels of folders inside a search list
LIST_CAP_S = 40          # seconds allowed to read one list to its end
TREE_CAP_S = 150         # seconds allowed to read one whole two-level list

VIS = "const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };"

# the choices on show right now. A chip that already holds an answer is not a choice (selectedItem).
OPTS_JS = "() => {" + VIS + r"""
  return [...document.querySelectorAll('[role=option]')]
    .filter(e => vis(e) && e.getAttribute('data-automation-id') !== 'selectedItem' && !e.closest('[data-automation-id=selectedItem]'))
    .map(e => { const po = e.querySelector('[data-automation-id=promptOption]');
                const leaf = e.querySelector('[data-uxi-multiselectlistitem-type]');
                return {text: ((po || e).innerText || '').replace(/\s+/g, ' ').trim(),
                        folder: !!leaf && leaf.getAttribute('data-uxi-multiselectlistitem-type') === '2'}; });
}"""

# scroll the open list down one step; returns how far it moved (0 = at the end, -1 = no list)
SCROLL_JS = "() => {" + VIS + r"""
  const o = [...document.querySelectorAll('[role=option]')].filter(e => vis(e) && e.getAttribute('data-automation-id') !== 'selectedItem')[0];
  if (!o) return -1;
  let c = o.parentElement;
  while (c && c !== document.body && c !== document.documentElement && c.scrollHeight <= c.clientHeight + 2) c = c.parentElement;
  if (!c || c === document.body || c === document.documentElement) return 0;
  const b = c.scrollTop; c.scrollTop = b + Math.max(40, c.clientHeight * 0.8); return c.scrollTop - b;
}"""

TOP_JS = "() => {" + VIS + r"""
  const o = [...document.querySelectorAll('[role=option]')].filter(e => vis(e) && e.getAttribute('data-automation-id') !== 'selectedItem')[0];
  if (!o) return; let c = o.parentElement;
  while (c && c !== document.body && c.scrollHeight <= c.clientHeight + 2) c = c.parentElement;
  if (c && c !== document.body) c.scrollTop = 0;
}"""

CHOSEN_JS = """e => { const c = e.closest('[data-automation-id=multiSelectContainer]') || e.parentElement;
  return [...c.querySelectorAll('[data-automation-id=selectedItem]')].map(x => x.innerText.split(',')[0].trim()).join('; '); }"""


# ---------------------------------------------------------------- the boxes
def box(page, f):
    """The live element for this box. Workday redraws a box when it is clicked and the redraw drops our tag, so look again."""
    loc = engine.el(f)
    if loc.count():
        return loc, f
    f2 = engine.retag(page, f)
    return engine.el(f2), f2


def is_search(f):
    """Workday's search-and-select boxes list as plain text, but only a picked entry counts as an answer."""
    if f["kind"] != "text":
        return False
    try:
        return engine.el(f).evaluate("e => !!e.closest('[data-automation-id=multiSelectContainer]')")
    except Exception:
        return False


def boxes(page):
    """The questions on the page: the engine's own scan, minus buttons that are not questions and the hidden box under a drop-down."""
    got = engine.scan(page)
    combos = {x["field"] for x in got if x["kind"] == "combo"} | {x["label"] for x in got if x["kind"] == "combo"}
    out = []
    for f in got:
        text = f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", "")
        if UTILITY.search(text):
            continue
        if f["kind"] == "text" and (f["field"] in combos or f["label"] in combos):
            continue
        if f["kind"] == "text" and is_search(f):
            f["search"] = True
            try:
                f["value"] = engine.el(f).evaluate(CHOSEN_JS)          # the typed search text is not a choice
            except Exception:
                f["value"] = ""
        out.append(f)
    return out


def wait_ready(page, timeout=45):
    """The page is ready when its boxes stop changing: the same questions three looks in a row, one second apart.
    (An early look at a Workday form can catch it half drawn: one box, then the rest.) Returns (boxes, seconds, settled)."""
    t0 = time.time()
    last, same, got = None, 0, []
    while time.time() - t0 < timeout:
        got = boxes(page)
        sig = tuple((f["kind"], f["label"]) for f in got)
        same = same + 1 if sig == last and got else 0
        last = sig
        if same >= 3:
            return got, time.time() - t0, True
        page.wait_for_timeout(1000)
    return got, time.time() - t0, False


# ---------------------------------------------------------------- reading lists
def close_list(page):
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)
    try:
        if any(fr.evaluate("() => document.querySelectorAll('[role=option]').length") for fr in page.frames):
            page.mouse.click(5, 300)                       # Escape does not close Workday's search lists; a click on the margin does
            page.wait_for_timeout(350)
    except Exception:
        pass


def read_open(fr, cap=LIST_CAP_S):
    """Read the open list from top to end, scrolling as it loads more. Returns ([{text, folder}], reached_the_end)."""
    seen, t0, end = {}, time.time(), False
    try:
        fr.evaluate(TOP_JS)
    except Exception:
        pass
    for _ in range(300):
        for o in fr.evaluate(OPTS_JS):
            if o["text"] and not PLACEHOLDER.match(o["text"]) and o["text"] not in seen:
                seen[o["text"]] = o["folder"]
        moved = fr.evaluate(SCROLL_JS)
        fr.wait_for_timeout(180)
        if moved <= 0:
            end = True
            break
        if time.time() - t0 > cap:
            break
    return [{"text": t, "folder": fo} for t, fo in seen.items()], end


def click_row(page, fr, name):
    """Click the entry with exactly this text in the open list, scrolling down to find it. Folders open; nothing is picked."""
    rx = re.compile(r"^\s*" + re.escape(name) + r"\s*$")
    try:
        fr.evaluate(TOP_JS)
    except Exception:
        pass
    for _ in range(300):
        rows = fr.locator("[role=option]:visible:not([data-automation-id=selectedItem])").filter(has_text=rx)
        if rows.count():
            rows.first.click()
            page.wait_for_timeout(900)
            return True
        if fr.evaluate(SCROLL_JS) <= 0:
            return False
        fr.wait_for_timeout(180)
    return False


def open_box(loc):
    """Open a box. A box that already holds a chip has the chip on top of its input, so click the box's own outline instead."""
    try:
        loc.click(timeout=4000)
    except Exception:
        loc.evaluate("e => (e.closest('[data-automation-id=multiSelectContainer]') || e).click()")
        loc.click(timeout=4000, force=True)


def read_tree(page, f, path=(), depth=1, clock=None):
    """One level of a search list: reopen it, walk down `path`, read what is there, close. Folders are read the same way."""
    clock = clock if clock is not None else {"t0": time.time(), "partial": False}
    loc, f = box(page, f)
    open_box(loc)
    page.wait_for_timeout(900)
    fr = f["frame"]
    for name in path:
        if not click_row(page, fr, name):
            close_list(page)
            clock["partial"] = True
            return [], False
    items, end = read_open(fr)
    close_list(page)
    print(f"      {'  ' * (depth - 1)}level {depth} {' > '.join(path) or '(top)'}: {len(items)} entries, "
          f"{sum(i['folder'] for i in items)} folders, {'to the end' if end else 'NOT to the end'}", flush=True)
    node = []
    for it in items:
        if it["folder"] and depth < MAX_DEPTH and time.time() - clock["t0"] < TREE_CAP_S:
            kids, kend = read_tree(page, f, path + (it["text"],), depth + 1, clock)
            node.append({"text": it["text"], "children": kids})
            end = end and kend
        else:
            if it["folder"]:
                clock["partial"] = True
            node.append({"text": it["text"]})
    return node, end and not clock["partial"]


def read_dropdown(page, f):
    loc, f = box(page, f)
    loc.click()
    page.wait_for_timeout(800)
    items, end = read_open(f["frame"])
    close_list(page)
    return [i["text"] for i in items], end


def leaves(tree):
    return [x for n in tree for x in (leaves(n["children"]) if n.get("children") is not None else [n["text"]])]


# ---------------------------------------------------------------- one box -> one clean row
KIND = {"text": "short text", "written": "long text", "date": "date", "radio": "choose one", "choice": "dropdown",
        "listbox": "dropdown", "multichoice": "tick any", "checkbox": "tick box", "file": "file upload", "combo": "type-ahead"}


def row(n, f):
    kind = "search list" if f.get("search") else KIND.get(f["kind"], f["kind"])
    r = {"n": n, "question": f["label"] or f["name"], "kind": kind, "required": bool(f["req"]), "now": f.get("value") or "",
         "field": f["field"]}
    return r


def read_choices(page, f, r):
    """Fill in r['choices'] (flat) or r['tree'] (two-level) by opening the box. Returns a note when the list could not be read in full."""
    try:
        if f.get("search"):
            tree, end = read_tree(page, f)
            if any(n.get("children") is not None for n in tree):
                r["tree"] = tree
            r["choices"] = leaves(tree)
            r["kind"] = "two-level search list" if r.get("tree") else "search list"
            return "" if end and tree else "list may be incomplete"
        if f["kind"] == "listbox":
            r["choices"], end = read_dropdown(page, f)
            return "" if end and r["choices"] else ("no choices found" if not r["choices"] else "list may be incomplete")
        if f["kind"] in ("choice", "radio", "multichoice"):
            r["choices"] = list(f.get("opts") or [])
            return "" if r["choices"] else "no choices found"
    except Exception as ex:
        close_list(page)
        return f"could not read the choices ({type(ex).__name__})"
    return ""


def describe(r):
    """One short line for the Test page."""
    bits = [r["kind"] + (", required" if r["required"] else ""), f"now: {r['now']!r}" if r["now"] else "empty now"]
    if r.get("tree"):
        bits.append(f"{len(r['tree'])} groups, {len(r['choices'])} choices: " +
                    ", ".join(f"{n['text']} ({len(leaves([n]))})" for n in r["tree"]))
    elif r.get("choices") is not None and r["kind"] not in ("short text", "long text", "date", "file upload", "tick box"):
        ch = r["choices"]
        bits.append(f"{len(ch)} choices: " + ", ".join(ch[:8]) + (" ..." if len(ch) > 8 else ""))
    if r.get("note"):
        bits.append("NOTE: " + r["note"])
    return " | ".join(bits)


# ---------------------------------------------------------------- the whole page
def scrape(page, step=1, label="", only=None):
    """Read the boxes and every choice, save and print the list. Fills nothing.
    only = a set of field names: read just those boxes (the ones the script could not fill). None = every box, after waiting for the page to settle."""
    if only is None:
        print("  step 2: waiting for the page to finish loading ...", flush=True)
        found, waited, settled = wait_ready(page)
        print(f"  page {'settled' if settled else 'NOT settled'} after {waited:.0f}s with {len(found)} boxes", flush=True)
        look = []
    else:
        look = [f for f in boxes(page) if f["field"] in only]                  # a fresh look: filling may have redrawn the form
        found, settled = [f for f in look if not f["value"]], True
        for f in look:
            if f["value"]:                                      # a chip or text is there: filled, the fill's own read-back just missed it
                print(f"  =  {f['label'][:50]} already holds {f['value']!r}: not read", flush=True)
        print(f"  reading the {len(found)} box(es) the script could not fill ...", flush=True)
    t0 = time.time()
    rows = []
    for n, f in enumerate(found, 1):
        r = row(n, f)
        tb = time.time()
        note = read_choices(page, f, r)
        r["seconds"] = round(time.time() - tb, 1)
        if note:
            r["note"] = note
        rows.append(r)
        print(f"  [{n}/{len(found)}] {r['question'][:60]} -> {r['seconds']}s | {describe(r)[:140]}", flush=True)
    # one last look: did reading change anything on the page?
    after = boxes(page)
    changed = [f["label"] for f, r in zip(found, rows) if (next((x for x in after if x["label"] == f["label"]), {}).get("value") or "") != r["now"]]
    out = {"taken_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "url": page.url, "page_number": step,
           "headings": [h for h in engine.headings(page) if h][:3], "settled": settled, "seconds_to_read": round(time.time() - t0),
           "boxes": rows, "changed_by_reading": changed,
           "already_filled": [f["label"] for f in look if f["value"]] if only is not None else []}
    OUT.mkdir(exist_ok=True)
    name = re.sub(r"[^a-z0-9]+", "-", (label or engine.tenant_of(page.url) or "page").lower()).strip("-")[:40]
    path = OUT / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{name}_page{step}.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    out["path"] = str(path)
    print(f"  saved the list: {path}", flush=True)
    if changed:
        print(f"  !  reading changed these boxes: {changed}", flush=True)
    return out


# ---------------------------------------------------------------- steps 5-7: ask the AI about the leftover boxes, then apply
SKIP_KINDS = ("file upload", "search list", "two-level search list", "date")     # not handed to the AI


def ask_ai(rows, path=None):
    """Steps 5 and 6. Send the boxes still empty (with their choices) and the fact sheet to the AI; return {field: answer}.
    Prints the reply. The prompt and reply are saved beside the list (path = the list's JSON file)."""
    import ai_fill
    qs = [{"id": r["field"], "label": r["question"], "options": r.get("choices") or [], "kind": r["kind"], "required": r["required"]}
          for r in rows if not r["now"] and r["kind"] not in SKIP_KINDS]
    prompt, _ = ai_fill.page_prompt(qs)
    if prompt is None:
        print("  step 5: nothing to ask the AI", flush=True)
        return {}
    print(f"  step 5: asking the AI about {len(qs)} box(es) ({len(prompt)} characters sent) ...", flush=True)
    t0 = time.time()
    got = ai_fill.answer_page(qs)                          # {id: (answer, source)}; an answer not in the choices is already dropped
    print(f"  step 6: the AI replied in {time.time() - t0:.0f}s:", flush=True)
    for r in rows:
        if r["field"] in got:
            print(f"      {r['question'][:55]} -> {got[r['field']][0]!r}", flush=True)
        elif r["field"] in {q['id'] for q in qs}:
            print(f"      {r['question'][:55]} -> no answer (null or not one of the choices)", flush=True)
    if path:
        side = Path(path).with_name(Path(path).stem + "_ai.json")
        side.write_text(json.dumps({"prompt": prompt, "answers": {k: v[0] for k, v in got.items()}}, indent=2, ensure_ascii=False))
    return {k: v[0] for k, v in got.items()}


def shown(page, f):
    """What the page shows for this box right now, read from the page."""
    k = f["kind"]
    if k == "radio":                                         # Workday radios use aria-checked, so trust the scan's own reading
        return (f.get("value") or "").strip()
    loc = engine.el(f)
    if not loc.count():
        return ""
    if k == "listbox":
        return loc.inner_text().strip()
    if k == "checkbox":
        return "ticked" if engine.el(f, 0).is_checked() else "not ticked"
    return (f.get("value") or "").strip()


def apply_answers(page, rows, answers):
    """Step 7. Put each answer into its box, then read the page to see if it really holds. Returns one dict per answer.
    Never presses Next or Submit."""
    out = []
    for r in rows:
        if r["field"] not in answers:
            continue
        ans = answers[r["field"]]
        res = {"question": r["question"], "field": r["field"], "answer": ans, "applied": False, "page_shows": ""}
        look = [f for f in boxes(page) if f["field"] == r["field"] and (f["label"] or f["name"]) == r["question"]] or \
               [f for f in boxes(page) if f["field"] == r["field"]]
        if not look:
            res["note"] = "box not found on the page"
            out.append(res)
            continue
        f = look[0]
        try:
            if f["kind"] == "listbox":
                loc, f = box(page, f)
                open_box(loc)
                page.wait_for_timeout(600)
                res["applied"] = click_row(page, f["frame"], ans)
                close_list(page)
            else:
                res["applied"] = bool(engine.fill_field(page, f, ans))
        except Exception as ex:
            res["note"] = f"{type(ex).__name__}: {str(ex)[:80]}"
            close_list(page)
        page.wait_for_timeout(500)
        after = [x for x in boxes(page) if x["field"] == r["field"]]
        res["page_shows"] = shown(page, after[0]) if after else ""
        res["verified"] = bool(res["applied"] and (norm_eq(res["page_shows"], ans) or (f["kind"] == "checkbox" and res["page_shows"])))
        print(f"  {'ok' if res['verified'] else '!!'} step 7: {r['question'][:50]} <- {ans!r}; page shows {res['page_shows']!r}"
              + (f" ({res['note']})" if res.get("note") else ""), flush=True)
        out.append(res)
    return out


def norm_eq(a, b):
    return re.sub(r"\W+", "", str(a)).lower() == re.sub(r"\W+", "", str(b)).lower()
