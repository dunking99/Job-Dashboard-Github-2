"""The shared form engine every non-Greenhouse filler uses.

  scan(page)            every visible question on the current page (all frames, open shadow roots): label, kind, options
  answer(...)           applicant.json -> saved answers (same rules as Greenhouse) -> a few extra profile fields
  fill_field(...)       types / picks / ticks / uploads one answer
  run(...)              the page loop: sign in if needed, wait for email codes, fill a page, press Next, ... and STOP
                        on the Review page or on any page whose only way on is Submit / Apply / Send.

Safety: the only buttons this file ever clicks are (a) "Next / Continue / Save and continue" style buttons whose text
does NOT contain submit/apply/send/finish/confirm, (b) sign-in buttons on a page with a password box (only when the
password came from the Keychain), (c) create-account buttons, only with --create-account. In --test mode it fills the
first page and clicks nothing that sends data.
"""
import contextvars
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import apply  # noqa: E402  (answer_for, best_option, norm, profile_key, word_limit, FILE_FIELDS)
import keychain  # noqa: E402

SUBMIT_RE = re.compile(r"\b(submit|send|apply|finish|complete|confirm|withdraw|delete|remove|sign and)\b", re.I)
NEXT_RE = re.compile(r"^\s*(next|continue|save (and|&) continue|save (and|&) next|next step|next page|proceed|"
                     r"save and proceed|continue application|continue to next (step|page)|save (&|and) proceed)\b", re.I)
SIGNIN_RE = re.compile(r"^\s*(sign ?in|log ?in|login|continue|next)\s*$", re.I)
CREATE_RE = re.compile(r"\b(create (an |my )?account|register|sign up|create profile)\b", re.I)
REVIEW_RE = re.compile(r"^\s*(application review|review( your application| and submit| application)?|check your answers( before .*)?|"
                       r"application summary|summary)\s*$", re.I)
CODE_RE = re.compile(r"(verification|one[- ]time|security|confirmation|access|passcode) code|enter (the|your) code|"
                     r"we('ve| have) (just )?(sent|emailed) (you )?(a|an|the) (code|email|link)|check your (email|inbox)|"
                     r"verify your email|confirm your (email|identity)", re.I)
SKIP_RE = re.compile(r"honey-?pot|beecatcher|captcha|g-recaptcha|h-captcha|languageSelector|language selector|"
                     r"searchKeyword|^search\b|cookie|job alert|receive an alert|alert frequency", re.I)
SIGN_RE = re.compile(r"e-?signature|^signature|sign your name|electronic signature", re.I)
YES = {"yes", "y", "true", "1", "agree", "i agree", "tick", "ticked"}
PREFILL_OK = ("email", "_full_name", "first_name", "last_name")


# "script" (stored answers and rules, the default) or "ai" (the model answers each box). Set per run by the Test tab.
ANSWER_MODE = contextvars.ContextVar("answer_mode", default="script")
NO_AI = contextvars.ContextVar("no_ai", default=False)      # v2: while the script fills what it already knows, nothing is sent to the AI


def answer(c, me, key, comp, field, label, kind, options=None):
    """Delegate to the single unified matcher in apply.answer_for. The AI is asked last, once."""
    if ANSWER_MODE.get() == "ai":
        import ai_fill
        ans, src = ai_fill.answer(label, kind, options)
        if ans is not None:
            return ans, src
        # The model has no answer (or is not sent the details, such as names and agreement ticks): the rules answer, as in script mode.
    ans, src = apply.answer_for(c, me, key, comp, field, label, kind, options)
    if ans is None:
        short = re.sub(r"[\s?:.]+$", "", label or "")
        if short != label:
            ans, src = apply.answer_for(c, me, key, comp, field, short, kind, options)
    if ans is None and not NO_AI.get():
        ans, src = apply.answer_for(c, me, key, comp, field, label, kind, options, ai=True)
    return ans, src


# ---------------------------------------------------------------- scanning
SCAN_JS = r"""
(prefix) => {
  const out = [];
  const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
                     return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = e => (e ? (e.innerText || e.textContent || '') : '').replace(/\s+/g, ' ').trim();
  const roots = [document];
  const all = [];
  while (roots.length) { const r = roots.shift();
    r.querySelectorAll('*').forEach(e => { all.push(e); if (e.shadowRoot) roots.push(e.shadowRoot); }); }
  const byId = id => { for (const e of all) if (e.id === id) return e; return null; };
  function labelOf(e) {
    let t = '';
    if (e.labels && e.labels.length) t = [...e.labels].map(l => txt(l)).join(' ');
    if (!t && e.getAttribute('aria-labelledby')) t = e.getAttribute('aria-labelledby').split(/\s+/).map(i => txt(byId(i))).join(' ');
    if (!t && e.getAttribute('aria-label')) t = e.getAttribute('aria-label');
    if (!t) { let p = e.parentElement;
      for (let i = 0; i < 6 && p && !t; i++, p = p.parentElement) {
        const cand = p.querySelector(':scope > label, :scope > legend, :scope > [class*=label i], :scope > [class*=Label], :scope > [class*=question i], :scope > h3, :scope > h4, :scope > p');
        if (cand && !cand.contains(e)) t = txt(cand);
      } }
    if (!t) t = e.placeholder || e.name || e.id || '';
    return t.slice(0, 400);
  }
  function groupLabel(e) {
    const g = e.closest('fieldset, [role=radiogroup], [role=group]');
    if (g) { const l = g.querySelector('legend'); if (l && txt(l)) return txt(l);
             if (g.getAttribute('aria-labelledby')) { const t = g.getAttribute('aria-labelledby').split(/\s+/).map(i => txt(byId(i))).join(' '); if (t) return t; }
             if (g.getAttribute('aria-label')) return g.getAttribute('aria-label'); }
    let p = (g || e).parentElement;
    for (let i = 0; i < 6 && p; i++, p = p.parentElement) {
      const cand = p.querySelector(':scope > label, :scope > legend, :scope > [class*=label i], :scope > [class*=question i], :scope > h3, :scope > h4, :scope > p, :scope > div > label');
      if (cand && !cand.querySelector('input')) return txt(cand);
    }
    return e.name || '';
  }
  const groups = {};
  let n = 0;
  for (const e of all) {
    const tag = e.tagName.toLowerCase();
    let kind = null, opts = [], value = '';
    const type = (e.getAttribute('type') || '').toLowerCase();
    if (tag === 'input') {
      if (['hidden', 'submit', 'button', 'image', 'reset', 'search'].includes(type)) continue;
      if (type === 'file') kind = 'file';
      else if (type === 'radio' || type === 'checkbox') {
        if (!vis(e) && !vis(e.parentElement) && !(e.labels && e.labels[0] && vis(e.labels[0]))) continue;
        const gname = (e.name || groupLabel(e)) + '|' + type;
        const own = e.labels && e.labels.length ? txt(e.labels[0]) : (e.getAttribute('aria-label') || txt(e.parentElement));
        if (!groups[gname]) { groups[gname] = {idx: n++, type, items: [], label: groupLabel(e), req: false}; }
        const g = groups[gname];
        e.setAttribute('data-jf', prefix + g.idx + '-' + g.items.length);
        g.items.push({own, checked: e.checked});
        g.req = g.req || e.required || e.getAttribute('aria-required') === 'true';
        continue;
      }
      else if (e.getAttribute('role') === 'combobox' || e.getAttribute('aria-autocomplete') === 'list' || e.getAttribute('list')) kind = 'combo';
      else kind = (type === 'date') ? 'date' : 'text';
      value = e.value || '';
    } else if (tag === 'textarea') { kind = 'written'; value = e.value || ''; }
    else if (tag === 'select') { kind = 'choice'; opts = [...e.options].map(o => txt(o)).filter(o => o && !/^(select|choose|please select|--)/i.test(o));
      value = e.selectedIndex > 0 ? txt(e.options[e.selectedIndex]) : ''; }
    else if (tag === 'button' && e.getAttribute('aria-haspopup') === 'listbox') { kind = 'listbox';
      value = txt(e); if (/^(select one|select|choose|please select)/i.test(value)) value = ''; }
    else if (e.getAttribute('role') === 'combobox' && tag !== 'input' && !e.querySelector('input')) { kind = 'listbox'; value = txt(e);
      if (/^(select|choose|please select)/i.test(value)) value = ''; }
    else continue;
    if (kind !== 'file' && !vis(e)) continue;
    if (e.disabled || e.readOnly && kind !== 'listbox') continue;
    const id = prefix + (n++);
    e.setAttribute('data-jf', id);
    let label = labelOf(e);
    if (kind === 'listbox') label = label.replace(/\b(select one|required)\b/ig, '').trim();
    const req = e.required || e.getAttribute('aria-required') === 'true' || /\*\s*$|\(required\)|\brequired\b/i.test(label);
    out.push({jf: id, kind, label, req, opts, value, name: e.name || e.id || '', accept: e.getAttribute('accept') || '',
              type, auto: e.getAttribute('data-automation-id') || '', ph: e.placeholder || ''});
  }
  for (const [k, g] of Object.entries(groups)) {
    const kind = g.type === 'radio' ? 'choice' : (g.items.length > 1 ? 'multichoice' : 'checkbox');
    const label = kind === 'checkbox' ? (g.items[0].own || g.label) : g.label;
    const req = g.req || /\*\s*$|\(required\)/i.test(label);
    out.push({jf: prefix + g.idx, kind: kind === 'choice' ? 'radio' : kind, label: label.slice(0, 400), req,
              opts: g.items.map(i => i.own), value: g.items.filter(i => i.checked).map(i => i.own).join('; '),
              name: k.split('|')[0], group: true});
  }
  out.sort((a, b) => { const ea = document.querySelector('[data-jf="' + (a.group ? a.jf + '-0' : a.jf) + '"]');
                       const eb = document.querySelector('[data-jf="' + (b.group ? b.jf + '-0' : b.jf) + '"]');
                       if (!ea || !eb) return 0; return ea.compareDocumentPosition(eb) & 2 ? 1 : -1; });
  return out;
}
"""


def clean_label(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    s = re.split(r"\s*✱", s)[0] if "✱" in s and not s.startswith("✱") else s.replace("✱", "")
    s = re.sub(r"\s*(\*|\(required\)|required)\s*$", "", s, flags=re.I).strip()
    s = re.sub(r"^\s*\*\s*", "", s)
    return s


def scan(page):
    """All visible questions on the page: list of dicts with frame, jf (element tag), kind, label, req, opts, value."""
    out = []
    for i, fr in enumerate(page.frames):
        try:
            got = fr.evaluate(SCAN_JS, f"f{i}x")
        except Exception:
            continue
        for f in got:
            f["frame"] = fr
            f["label"] = clean_label(f["label"])
            f["field"] = file_field(f) if f["kind"] == "file" else (f.get("name") or norm(f["label"])[:60])
            out.append(f)
    return out


def norm(s):
    return apply.norm(s)


def file_field(f):
    t = (f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", "")).lower()
    if "cover" in t:
        return "cover_letter"
    if bool(re.search(r"\b(cv|resume|curriculum\s+vitae)\b", t)):
        return "resume"
    return f.get("name") or norm(f.get("label", ""))[:60] or "file"


def kind_for_answers(f):
    """The kind used for answer lookup / the questions table (Greenhouse words)."""
    k = f["kind"]
    return {"radio": "choice", "listbox": "choice", "combo": "choice", "checkbox": "choice", "date": "text"}.get(k, k)


# ---------------------------------------------------------------- filling one field
def el(f, i=None):
    sel = f'[data-jf="{f["jf"]}-{i}"]' if i is not None else f'[data-jf="{f["jf"]}"]'
    return f["frame"].locator(sel).first


def visible_options(page, frame=None):
    """Option elements currently shown in an open drop-down (any frame)."""
    frames = [frame] if frame else page.frames
    for fr in frames:
        loc = fr.locator("[role=option]:visible, [data-automation-id=promptOption]:visible, li[role=menuitem]:visible, "
                         ".select2-results__option:visible, .autocomplete-suggestion:visible, ul.ui-autocomplete li:visible")
        if loc.count():
            return loc
    return None


def pick_from_open_list(page, f, ans, typed=True):
    loc = visible_options(page, f["frame"]) or visible_options(page)
    if not loc:
        return None, False
    texts = []
    for i in range(min(loc.count(), 200)):
        try:
            texts.append(loc.nth(i).inner_text().strip())
        except Exception:
            texts.append("")
    opt, exact = apply.best_option(ans, [t for t in texts if t])
    if not opt and typed and len([t for t in texts if t]) == 1:
        opt, exact = [t for t in texts if t][0], False
    if not opt:
        return None, False
    loc.nth(texts.index(opt)).click()
    return opt, exact


def pick_option(ans, opts):
    return apply.best_option(ans, opts)


def fill_field(page, f, ans, me=None):
    """True when filled. Prints its own '?' / '!' lines."""
    k = f["kind"]
    e = el(f) if not f.get("group") else None
    if k == "file":
        import os
        if not ans or not os.path.exists(ans):
            print(f"  !  file not found: {ans}")
            return False
        el(f).set_input_files(ans)
        page.wait_for_timeout(1500)
        return True
    if k in ("text", "date", "written"):
        e.click()
        e.fill(str(ans))
        if k == "text":
            e.press("Tab")
        return True
    if k == "choice":                                     # <select>
        opt, exact = apply.best_option(ans, f["opts"])
        if not opt:
            print(f"  !  {ans!r} is not one of the choices: {f['opts'][:8]}")
            return False
        e.select_option(label=opt) if _has_label(e, opt) else e.select_option(opt)
        _note(opt, exact, ans)
        return True
    if k == "radio":
        opt, exact = apply.best_option(ans, f["opts"])
        if not opt:
            print(f"  !  {ans!r} is not one of the choices: {f['opts'][:8]}")
            return False
        r = el(f, f["opts"].index(opt))
        try:
            r.check(force=True)
        except Exception:
            r.click(force=True)
        _note(opt, exact, ans)
        return True
    if k == "multichoice":
        done = 0
        for w in [s.strip() for s in str(ans).split(";") if s.strip()]:
            opt, exact = apply.best_option(w, f["opts"])
            if not opt:
                print(f"  !  {w!r} is not one of the ticks: {f['opts'][:8]}")
                continue
            el(f, f["opts"].index(opt)).check(force=True)
            done += 1
            _note(opt, exact, w)
        return done > 0
    if k == "checkbox":
        want = norm(str(ans)) in YES or str(ans) in [str(o) for o in f.get("opts") or []]   # a lone box answered with its own text
        b = el(f, 0)
        b.check(force=True) if want else b.uncheck(force=True)
        return True
    if k == "combo":                                      # type, then pick the suggestion
        e.click()
        e.fill("")
        e.type(str(ans), delay=40)
        page.wait_for_timeout(1500)
        opt, exact = pick_from_open_list(page, f, ans)
        if opt:
            _note(opt, exact, ans)
            return True
        if e.evaluate("x => x.getAttribute('role') === 'combobox' || !!x.getAttribute('list')"):
            e.press("Enter")
            page.wait_for_timeout(500)
            print(f"  ?  typed {ans!r} and pressed Enter (no matching suggestion seen): check it")
        return True
    if k == "listbox":                                    # button that opens a list (Workday, Oracle)
        e.click()
        page.wait_for_timeout(800)
        opt, exact = pick_from_open_list(page, f, ans, typed=False)
        if not opt:
            try:
                page.keyboard.type(str(ans)[:20], delay=40)
                page.wait_for_timeout(800)
                opt, exact = pick_from_open_list(page, f, ans, typed=False)
            except Exception:
                pass
        if not opt:
            page.keyboard.press("Escape")
            print(f"  !  {ans!r} is not offered in the list on the page: left for you")
            return False
        _note(opt, exact, ans)
        return True
    return False


def _has_label(e, opt):
    return e.evaluate("(s, o) => [...s.options].some(x => x.text.trim() === o)", opt)


def _note(opt, exact, ans):
    if not exact:
        print(f"  ?  chose {opt!r} for your answer {ans!r}: check it")


# ---------------------------------------------------------------- page-level helpers
BTN_TEXT_JS = """e => { const h = e.getRootNode && e.getRootNode().host;
  return (e.innerText || '').trim() || e.value || e.getAttribute('aria-label') || (e.textContent || '').trim()
         || (h ? (h.innerText || h.textContent || '').trim() : ''); }"""


def buttons(page):
    """(frame, locator, text) for every visible button-like element, in all frames."""
    out = []
    for fr in page.frames:
        try:
            loc = fr.locator("button:visible, input[type=submit]:visible, input[type=button]:visible, a[role=button]:visible, "
                             "[data-automation-id*=Button]:visible, a.btn:visible, a.button:visible")
            for i in range(min(loc.count(), 80)):
                b = loc.nth(i)
                try:
                    t = (b.evaluate(BTN_TEXT_JS) or "").strip()
                except Exception:
                    t = ""
                out.append((fr, b, re.sub(r"\s+", " ", t)))
        except Exception:
            pass
    return out


def find_next(page):
    """The Next / Continue button, never anything that submits."""
    for fr, b, t in buttons(page):
        if t and NEXT_RE.search(t) and not SUBMIT_RE.search(t) and len(t) < 40:
            return b, t
    return None, None


def has_submit(page):
    return [t for _, _, t in buttons(page) if t and SUBMIT_RE.search(t) and len(t) < 50]


def page_text(page, n=6000):
    try:
        return page.locator("body").inner_text(timeout=3000)[:n]
    except Exception:
        return ""


def headings(page):
    hs = []
    for fr in page.frames:
        try:
            hs += [re.sub(r"\s+", " ", h).strip() for h in fr.locator("h1:visible, h2:visible, h3:visible, [role=heading]:visible").all_inner_texts()]
        except Exception:
            pass
    return hs


def looks_like_review(page):
    return any(REVIEW_RE.match(h) for h in headings(page))


def password_boxes(page):
    n = 0
    for fr in page.frames:
        try:
            n += fr.locator("input[type=password]:visible").count()
        except Exception:
            pass
    return n


def wait_until(page, test, seconds, what):
    """Poll test() every 3 s; True when it became true."""
    print(f"  ..  waiting up to {seconds // 60} min for you: {what}", flush=True)
    end = time.time() + seconds
    while time.time() < end:
        try:
            if test():
                return True
        except Exception:
            pass
        page.wait_for_timeout(3000)
    return False


def tenant_of(url):
    from urllib.parse import urlparse
    host = urlparse(url).hostname or ""
    parts = host.split(".")
    if "myworkdaysite" in host:
        m = re.search(r"/recruiting/([^/]+)", url)
        return m.group(1) if m else host
    if parts[0] in ("www", "careers", "jobs", "apply", "career", "recruitment") and len(parts) > 2:
        return parts[1]
    return parts[0]


# ---------------------------------------------------------------- account pages
def email_box(page):
    for fr in page.frames:
        loc = fr.locator("input[type=email]:visible, input[name*=email i]:visible, input[id*=email i]:visible, "
                         "input[name*=user i]:visible, input[autocomplete=username]:visible, input[name=login_name]:visible")
        if loc.count():
            return loc.first
    return None


def handle_account(page, ctx):
    """Called when the page has password boxes. Returns 'ok' (we are past it), 'needs_you', 'stop'."""
    me, platform, tenant, opts = ctx["me"], ctx["platform"], ctx["tenant"], ctx["opts"]
    watch = getattr(opts, "watch", True)
    email = me.get("email", "")
    n = password_boxes(page)
    if n >= 2:                                                # create-account page
        if ctx["test"]:
            print("  stop: this is a create-account page. Test mode never creates accounts.")
            return "stop"
        if not getattr(opts, "create_account", False):
            if not watch:
                print(f"  site needs an account ({platform} / {tenant}), --create-account not set: needs you.")
                return "needs_you"
            print(f"  this site needs an account ({platform} / {tenant}). Either run once with --create-account "
                  f"(makes it with your applicant.json details, password saved in Keychain), or make it yourself now.")
            ok = wait_until(page, lambda: password_boxes(page) == 0, opts.wait, "create the account / sign in in the apply Chrome")
            return "ok" if ok else "needs_you"
        pw = keychain.get(platform, tenant, email) or keychain.new_password(email=email)
        if not keychain.put(platform, tenant, email, pw):
            print("  !  the Keychain refused to save the new password: stopped (no account made)")
            return "stop"
        print(f"  password saved in Keychain as {keychain.service(platform, tenant)} (not shown)")
        for f in scan(page):
            if f["kind"] == "text" and f.get("type") == "password":
                el(f).fill(pw)
            elif f["kind"] == "text" and not f["value"]:
                ans, _ = answer(ctx["c"], me, ctx["key"], ctx["comp"], f["field"], f["label"], "text")
                if ans:
                    el(f).fill(str(ans))
            elif f["kind"] == "checkbox" and re.search(r"agree|terms|privacy|consent|accept", f["label"], re.I):
                el(f, 0).check(force=True)
                print(f"  ok ticked: {f['label'][:70]}")
        for fr, b, t in buttons(page):
            if CREATE_RE.search(t) and not re.search(r"submit|apply", t, re.I):
                print(f"  clicking {t!r} (you ran --create-account)")
                b.click()
                page.wait_for_timeout(4000)
                return "ok"
        print("  !  no create-account button found: press it yourself")
        if not watch:
            return "needs_you"
        return "ok" if wait_until(page, lambda: password_boxes(page) == 0, opts.wait, "finish creating the account") else "needs_you"

    # sign-in page
    pw = (keychain.get(platform, tenant, email) or keychain.shared(email)) if email else None
    if ctx["test"] or not pw:
        if ctx["test"]:
            print("  stop: sign-in page. Test mode never signs in.")
            return "stop"
        if not watch:
            print(f"  sign-in page and no saved password in Keychain for {platform} / {tenant}: needs you.")
            return "needs_you"
        plat_arg = f'"{platform}"' if " " in platform else platform.lower()
        print(f"  sign-in page and no saved password for {platform} / {tenant}. Sign in yourself in the apply Chrome "
              f"(or save it once: python keychain.py set {plat_arg} {tenant}). If you have no account yet, "
              f"run with --create-account.")
        ok = wait_until(page, lambda: password_boxes(page) == 0, opts.wait, "sign in")
        return "ok" if ok else "needs_you"

    # sign in with Keychain password
    box = email_box(page)
    if box:
        box.fill(email)
    for fr in page.frames:
        loc = fr.locator("input[type=password]:visible")
        if loc.count():
            loc.first.fill(pw)
            break
    for fr, b, t in buttons(page):
        if SIGNIN_RE.match(t):
            print(f"  signing in as {email} (password from Keychain)")
            b.click()
            page.wait_for_timeout(5000)
            break
    if password_boxes(page):
        if not watch:
            return "needs_you"
        ok = wait_until(page, lambda: password_boxes(page) == 0, opts.wait, "sign-in did not go through: sign in yourself")
        return "ok" if ok else "needs_you"
    return "ok"


ROBOT_RE = re.compile(r"quick check needed|i'?m not a robot|verify (that )?you are (a )?human|checking your browser|"
                      r"press (and|&) hold|are you a robot", re.I)


def robot_check(page):
    t = page_text(page, 2000)
    return bool(ROBOT_RE.search(t)) and len(t) < 1500


GONE_RE = re.compile(r"(position|job|vacancy|posting|advert) is no longer (active|available|open)|no longer accepting applications|"
                     r"(job|position|vacancy|posting) (has )?(closed|expired)|job (could )?not (be )?found|this job has expired", re.I)


def job_gone(page):
    return bool(GONE_RE.search(page_text(page, 4000)))


def code_step(page):
    return bool(CODE_RE.search(page_text(page, 3000))) and not scan_has_questions(page)


def scan_has_questions(page):
    fs = [f for f in scan(page) if f["kind"] != "file"]
    return len(fs) > 3


# ---------------------------------------------------------------- recording questions
def mod_of_key(c, key):
    try:
        import fillers
        r = c.execute("select platform from jobs where key=?", (key,)).fetchone()
        return fillers.get(r[0]) if r else None
    except Exception:
        return None


def record(c, key, step, fields):
    """Save the questions met on this page so `apply.py todo` lists them (key, field) unique per page."""
    if not key or ROBOT_RE.search(" ".join(f["label"] for f in fields)):
        return
    mod = mod_of_key(c, key)
    if mod and getattr(mod, "NAME", "") == "Greenhouse":
        # Greenhouse forms are single-page and questions are read via API/page into questions table; do not duplicate
        return
    for i, f in enumerate(fields):
        if f.get("type") == "password" or SKIP_RE.search(f["label"] + " " + f.get("name", "") + " " + f.get("auto", "")):
            continue
        kind = kind_for_answers(f)
        c.execute("insert or replace into questions values(?,?,?,?,?,?,?,?)",
                  (key, step * 100 + i, f"p{step}:{f['field']}"[:120], f["label"], kind, int(bool(f["req"])),
                   json.dumps(f["opts"][:60]), apply.word_limit(f["label"])))
    # a one-page public form is now fully known ('read'); multi-page / account sites stay 'browser' (later pages unseen)
    public = getattr(mod, "ONE_PAGE", False)
    c.execute("update jobs set read_at=?, state=case when state='browser' and ? then 'read' else state end where key=?",
              (datetime.now().isoformat(timespec="seconds"), int(public and bool(fields)), key))
    c.commit()


READ_VAL_JS = """
(el) => {
    if (!el) return '';
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (type === 'file') {
        if (el.files && el.files.length) return el.files[0].name;
        return '';
    }
    if (type === 'checkbox' || type === 'radio') {
        return el.checked ? (el.value || 'checked') : '';
    }
    if (tag === 'select') {
        if (el.selectedIndex >= 0 && el.options[el.selectedIndex]) {
            const t = el.options[el.selectedIndex].text.trim();
            if (!/^(select|choose|please select|--)/i.test(t)) return t;
        }
        return '';
    }
    const ctrl = el.closest('.select__control, [class*=control], [class*="select-container"], [class*=Select]');
    if (ctrl) {
        const sv = ctrl.querySelector('.select__single-value, [class*="single-value"], [class*="singleValue"], [class*="ValueContainer"]');
        if (sv && sv.innerText && sv.innerText.trim()) {
            return sv.innerText.trim();
        }
    }
    return el.value || el.innerText || '';
}
"""


ERROR_PAGE_RE = re.compile(
    r"\b(something went wrong|internal server error|error 500|500 error|application error|an error occurred|service unavailable|bad gateway|page not found|404 not found)\b",
    re.I
)


def looks_like_error_page(page):
    try:
        title = page.title() or ""
        if ERROR_PAGE_RE.search(title):
            return True
        for h in headings(page):
            if ERROR_PAGE_RE.search(h):
                return True
        body_txt = page.evaluate("() => document.body ? document.body.innerText.slice(0, 1500) : ''")
        if ERROR_PAGE_RE.search(body_txt) and len(scan(page)) == 0:
            return True
    except Exception:
        pass
    return False


def read_box_value(page, f):
    try:
        if f.get("group"):
            prefix = f["jf"]
            boxes = page.locator(f"[data-jf^='{prefix}-']")
            checked = []
            for i in range(boxes.count()):
                b = boxes.nth(i)
                if b.is_checked():
                    label = b.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : '') || (e.parentElement ? e.parentElement.innerText : '') || e.value || ''")
                    if label.strip():
                        checked.append(label.strip())
            return "; ".join(checked)
        e = el(f)
        if e.count() == 0:
            return ""
        val = e.first.evaluate(READ_VAL_JS)
        return (val or "").strip()
    except Exception:
        return ""


def is_sensitive(f):
    typ = (f.get("type") or "").lower()
    lbl = (f.get("label") or "").lower()
    nm = (f.get("name") or "").lower()
    knd = (f.get("kind") or "").lower()
    if typ == "password" or knd == "password":
        return True
    if re.search(r"\b(password|passcode)\b", lbl) or re.search(r"\b(password|passcode)\b", nm):
        return True
    if CODE_RE.search(lbl) or re.search(r"\b(verification|one[- ]time|access)\s+code\b", lbl):
        return True
    return False


def is_cv_field(f):
    if f.get("kind") != "file":
        return False
    t = (f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", "") + " " + f.get("field", "")).lower()
    if "cover" in t:
        return False
    return bool(re.search(r"\b(cv|resume|curriculum\s+vitae)\b", t))


def is_cover_field(f):
    t = (f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", "") + " " + f.get("field", "")).lower()
    if f.get("kind") == "file":
        return "cover" in t
    if f.get("kind") in ("written", "text"):
        return bool(re.search(r"\bcover(?:ing)?\s+letter\b|\bletter\s+of\s+motivation\b", t))
    return False


def record_box(ctx, step, field, question, value, source, required, why_blank=""):
    c = ctx.get("c")
    key = ctx.get("key")
    run_at = ctx.get("run_at")
    if not c or not key or not run_at:
        return
    try:
        apply.record_fill_box(c, key, run_at, step, field, question, value, source, required, why_blank)
    except Exception:
        pass


class FillResult(dict):
    """Structured result dictionary with plain string display."""
    __getattr__ = dict.get

    def __str__(self):
        st = self.get("status", "").upper()
        re = self.get("reason", "")
        pg = self.get("page", 1)
        stats = self.get("stats", {})
        f, l = stats.get("filled", 0), stats.get("left", 0)
        return f"[{st}] {re} (Page {pg}; filled {f}, left {l})"


def make_result(status, reason, step, ctx, total_f, total_l, total_rl, page=None):
    c = ctx.get("c")
    key = ctx.get("key")
    run_at = ctx.get("run_at")
    opts = ctx.get("opts")
    shot_path = ""
    if page and (status in ("stuck", "error") or getattr(opts, "screenshot", None)):
        shot_path = getattr(opts, "screenshot", None) or f"/tmp/fill_{re.sub(r'[^a-zA-Z0-9]+', '_', key or 'job')}_{step}.png"
        try:
            page.screenshot(path=shot_path, full_page=True)
            print(f"Screenshot saved: {shot_path}")
        except Exception:
            shot_path = ""

    cv_file = ctx.get("tailored_cv", "")
    cv_pages = ctx.get("cv_pages", 1)
    letter_action = ctx.get("letter_action", "")
    cv_desc = ctx.get("cv_error") or (f"{Path(cv_file).name} ({cv_pages} page{'s' if cv_pages > 1 else ''})" if cv_file else "None")

    cv_err = ctx.get("cv_error") or ""
    rec_cv = cv_err if cv_err else (Path(cv_file).name if cv_file else "")

    if c and key and run_at:
        try:
            apply.record_fill_run(
                c, key, run_at, status, reason, step,
                rec_cv,
                cv_pages, letter_action, total_f, total_l, shot_path
            )
        except Exception:
            pass

    return FillResult({
        "status": status,
        "reason": reason,
        "page": step,
        "filled": ctx.get("filled_items", []),
        "left": ctx.get("left_items", []),
        "stats": {"filled": total_f, "left": total_l, "req_left": total_rl},
        "screenshot": shot_path,
        "cv": cv_desc,
        "letter": letter_action or "None",
        "run_at": run_at,
    })


# ---------------------------------------------------------------- the page loop
def retag(page, f):
    """scan() numbers the boxes afresh each time, and an upload re-renders the form. Take this box's current tag by its field name."""
    now = scan(page)
    for same in (lambda x: x["field"] == f["field"] and x["label"] == f["label"] and x["kind"] == f["kind"],
                 lambda x: x["field"] == f["field"] and x["label"] == f["label"],
                 lambda x: x["field"] == f["field"]):
        hit = next((x for x in now if same(x)), None)
        if hit:
            return hit
    return f


def fill_page(page, ctx, fields=None, step=1):
    c, me, key, comp = ctx["c"], ctx["me"], ctx["key"], ctx["comp"]
    mod = ctx["mod"]
    fields = fields if fields is not None else scan(page)
    filled = left = req_left = 0
    dropdowns = {x["field"] for x in fields if x["kind"] == "combo"} | {x["label"] for x in fields if x["kind"] == "combo"}
    for f in fields:
        if is_sensitive(f) or SKIP_RE.search(f.get("label", "") + " " + f.get("name", "") + " " + f.get("auto", "")) or norm(f.get("label", "")) == "yes no":
            continue
        if f["kind"] == "text" and (f["field"] in dropdowns or f["label"] in dropdowns):   # the hidden text box under a dropdown is the same question
            continue
        f = retag(page, f)
        label = f["label"] or f["name"]

        # 1. Declaration or signature check: agreements are ticked, typed ones and signatures are not
        agreement = apply.is_agreement(label, kind_for_answers(f), f.get("opts"))
        if SIGN_RE.search(label) or (apply.is_declaration_or_signature(label) and not agreement):
            print(f"  -  left for you: {label[:80]} (declaration / signature: complete it yourself)")
            left += 1
            req_left += bool(f["req"])
            record_box(ctx, step, f["field"], label, "", "blank", f["req"], "Declaration / signature: left for applicant")
            ctx.setdefault("left_items", []).append({"question": label, "field": f["field"], "req": int(bool(f["req"])), "why": "Declaration / signature", "page": step})
            continue

        # 2. Tailored CV upload
        if is_cv_field(f):
            cv_file = ctx.get("tailored_cv") or me.get("cv_file", "")
            cv_pages = ctx.get("cv_pages", 1)
            import os
            if cv_file and os.path.exists(cv_file):
                try:
                    el(f).first.set_input_files(cv_file)
                    page.wait_for_timeout(1000)
                    val = read_box_value(page, f) or Path(cv_file).name
                    filled += 1
                    print(f"  ok {label[:60]} <- {val} (tailored CV, {cv_pages} page{'s' if cv_pages > 1 else ''})")
                    if cv_pages > 1:
                        print(f"  Note: tailored CV has {cv_pages} pages (runs past 1 page).")
                    record_box(ctx, step, f["field"], label, val, "stored", f["req"], f"Tailored CV ({cv_pages} pages)" if cv_pages > 1 else "")
                    ctx.setdefault("filled_items", []).append({"question": label, "field": f["field"], "value": val, "source": "stored", "page": step})
                    continue
                except Exception as ex:
                    print(f"  !  could not upload CV: {ex}")

        # 3. Cover letter handling
        if is_cover_field(f):
            need = ctx.get("cover_need", "none")
            approved = ctx.get("cover_approved", False)
            cov_pdf = ctx.get("cover_pdf")
            cov_text = ctx.get("cover_text", "")
            is_req = bool(f.get("req")) or (need == "needed")
            import os
            if approved:
                try:
                    if f["kind"] == "file" and cov_pdf and os.path.exists(cov_pdf):
                        el(f).first.set_input_files(cov_pdf)
                        page.wait_for_timeout(1000)
                        val = read_box_value(page, f) or Path(cov_pdf).name
                    else:
                        e_box = el(f).first
                        e_box.click()
                        e_box.fill(cov_text)
                        val = read_box_value(page, f) or cov_text[:50]
                    filled += 1
                    print(f"  ok {label[:60]} <- (approved cover letter)")
                    record_box(ctx, step, f["field"], label, val, "stored", int(is_req), "")
                    ctx.setdefault("filled_items", []).append({"question": label, "field": f["field"], "value": val, "source": "stored", "page": step})
                    ctx["letter_action"] = "Approved cover letter uploaded / filled"
                    continue
                except Exception as ex:
                    print(f"  !  could not fill cover letter: {ex}")
            else:
                # Not approved
                if is_req:
                    why = "Cover letter required by form but not approved in Desk" if f.get("req") else "Cover letter needed but not approved in Desk"
                    print(f"  -  left for you: {label[:80]} ({why})")
                    left += 1
                    req_left += 1
                    ctx["needed_cover_unapproved"] = True
                    ctx["letter_action"] = "Required but not approved (left blank)"
                    record_box(ctx, step, f["field"], label, "", "blank", 1, why)
                    ctx.setdefault("left_items", []).append({"question": label, "field": f["field"], "req": 1, "why": why, "page": step})
                    continue
                else:
                    print(f"  -  left for you: {label[:80]} (cover letter optional and not approved)")
                    left += 1
                    ctx["letter_action"] = "Optional (left blank)"
                    record_box(ctx, step, f["field"], label, "", "blank", 0, "Cover letter optional (left blank)")
                    ctx.setdefault("left_items", []).append({"question": label, "field": f["field"], "req": 0, "why": "Cover letter optional (left blank)", "page": step})
                    continue

        # 4. Platform specific fill hook
        hook = getattr(mod, "fill_hook", None)
        if hook:
            r = hook(page, f, ctx)
            if r is not None:
                val = read_box_value(page, f)
                if r and not val:                                 # Workday redraws a typed-in box and drops our tag: find it again
                    val = read_box_value(page, retag(page, f))
                h_ok = r[0] if isinstance(r, (tuple, list)) else bool(r)
                h_tag = ctx.pop("last_hook_tag", None)
                if not h_tag and isinstance(r, (tuple, list)) and len(r) >= 3:
                    h_tag = apply.answer_tag(r[1], r[2])
                h_tag = h_tag or "stored"

                if h_ok and val:
                    filled += 1
                    record_box(ctx, step, f["field"], label, val, h_tag, f["req"], "")
                    ctx.setdefault("filled_items", []).append({"question": label, "field": f["field"], "value": val, "source": h_tag, "page": step})
                else:
                    left += 1
                    req_left += bool(f["req"])
                    why_msg = "Platform hook could not fill" if not h_ok else "Box did not retain value in DOM"
                    record_box(ctx, step, f["field"], label, "", "blank", f["req"], why_msg)
                    ctx.setdefault("left_items", []).append({"question": label, "field": f["field"], "req": int(bool(f["req"])), "why": why_msg, "page": step})
                continue

        # 5. Already filled elements
        if f["value"] and f["kind"] not in ("file", "checkbox", "multichoice", "radio"):
            val = read_box_value(page, f) or f["value"]
            print(f"  =  already filled: {label[:60]} = {val[:40]!r}")
            filled += 1
            record_box(ctx, step, f["field"], label, val, "stored", f["req"], "")
            ctx.setdefault("filled_items", []).append({"question": label, "field": f["field"], "value": val, "source": "stored", "page": step})
            continue
        if f["kind"] == "radio" and f["value"]:
            val = read_box_value(page, f) or f["value"]
            print(f"  =  already chosen: {label[:60]} = {val[:40]!r}")
            filled += 1
            record_box(ctx, step, f["field"], label, val, "stored", f["req"], "")
            ctx.setdefault("filled_items", []).append({"question": label, "field": f["field"], "value": val, "source": "stored", "page": step})
            continue

        # 6. Standard answer lookup and filling
        ans, src = answer(c, me, key, comp, f["field"], label, kind_for_answers(f), f.get("opts"))
        if ans is not None and f["opts"] and f["kind"] in ("choice", "radio") and not apply.best_option(str(ans), f["opts"])[0]:
            saved = apply.answer_for(c, {}, key, comp, f["field"], label, kind_for_answers(f), f.get("opts"))
            ans, src = saved if saved[0] is not None and apply.best_option(str(saved[0]), f["opts"])[0] else (None, None)
        tag = apply.answer_tag(ans, src)

        if ans is None:
            left += 1
            req_left += bool(f["req"])
            print(f"  -  left for you: {label[:80]}{' (required)' if f['req'] else ''}")
            record_box(ctx, step, f["field"], label, "", "blank", f["req"], "No answer stored")
            ctx.setdefault("left_items", []).append({"question": label, "field": f["field"], "req": int(bool(f["req"])), "why": "No answer stored", "page": step})
            continue

        try:
            ok = fill_field(page, f, ans, me)
        except Exception as e:
            ok = False
            print(f"  !  could not fill {label[:60]}: {type(e).__name__}: {str(e)[:120]}")

        val = read_box_value(page, f)
        if ok and not val:                                # Workday redraws a box when it is typed into and the redraw drops our tag: find it again
            val = read_box_value(page, retag(page, f))
        if ok and val:
            filled += 1
            print(f"  ok {label[:60]} <- {val[:50]!r} ({src})")
            note = "Agreement ticked: read it before you press Submit" if agreement else ""
            if (src or "").startswith("guess: AI"):
                note = "AI picked the type: check this answer"
            if note:
                print(f"  ?  {note}: {label[:80]}")
            record_box(ctx, step, f["field"], label, val, tag, f["req"], note)
            ctx.setdefault("filled_items", []).append({"question": label, "field": f["field"], "value": val, "source": tag, "page": step})
        else:
            left += 1
            req_left += bool(f["req"])
            why_msg = f"Could not fill answer ({str(ans)[:30]})" if not ok else "Box threw value away in DOM"
            record_box(ctx, step, f["field"], label, "", "blank", f["req"], why_msg)
            ctx.setdefault("left_items", []).append({"question": label, "field": f["field"], "req": int(bool(f["req"])), "why": why_msg, "page": step})

    return filled, left, req_left


def run(page, mod, ctx):
    """Fill page after page; stop before anything that submits. Returns a structured FillResult."""
    opts, c, key = ctx["opts"], ctx["c"], ctx["key"]
    run_at = ctx.get("run_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ctx["run_at"] = run_at
    ctx["filled_items"] = []
    ctx["left_items"] = []
    watch = getattr(opts, "watch", True)
    total_f = total_l = total_rl = 0
    start_step = 1

    if getattr(opts, "cont", False) and key:
        try:
            max_pos = c.execute("select coalesce(max(pos), 0) from questions where key=?", (key,)).fetchone()[0]
            if max_pos >= 100:
                start_step = (max_pos // 100) + 1
        except Exception:
            pass

    last_sig = None
    step = start_step
    try:
        for step in range(start_step, start_step + opts.max_pages):
            page.wait_for_timeout(1000)
            dismiss_cookies(page)
            if getattr(mod, "before_page", None):
                mod.before_page(page, ctx)

            # 1. Closed job check
            if step == 1 and job_gone(page) and len(scan(page)) < 2:
                return make_result("closed", "The site says this job is closed / no longer active: nothing typed.", step, ctx, total_f, total_l, total_rl, page)

            # Error page check
            if looks_like_error_page(page):
                return make_result("error", f"Error page encountered on page {step} ('Something went wrong' / 500): STOPPED.", step, ctx, total_f, total_l, total_rl, page)

            # 2. Account / Sign-in check
            if password_boxes(page):
                acc_res = (getattr(mod, "account", None) or handle_account)(page, ctx)
                if acc_res == "needs_you":
                    return make_result("needs_you", f"Sign-in required on page {step}: needs you.", step, ctx, total_f, total_l, total_rl, page)
                if acc_res != "ok":
                    return make_result("needs_you", f"Stopped at account page {step}.", step, ctx, total_f, total_l, total_rl, page)
                page.wait_for_timeout(2000)

            # 3. Robot check
            if robot_check(page):
                print("  a robot check is showing ('Quick check' / 'I'm not a robot')")
                if not watch:
                    return make_result("needs_you", f"Robot check ('Quick check' / 'I'm not a robot') detected on page {step}.", step, ctx, total_f, total_l, total_rl, page)
                if ctx.get("test") or not wait_until(page, lambda: not robot_check(page), opts.wait, "the robot check"):
                    return make_result("needs_you", f"Timed out waiting for robot check on page {step}.", step, ctx, total_f, total_l, total_rl, page)
                page.wait_for_timeout(2000)
                if hasattr(mod, "start"):
                    mod.start(page, ctx)
                    page = ctx.get("page", page)

            # 4. Code step
            if code_step(page):
                print("  enter the code from your email in the apply Chrome")
                if not watch:
                    return make_result("needs_you", f"Email or verification code required on page {step}.", step, ctx, total_f, total_l, total_rl, page)
                if ctx.get("test") or not wait_until(page, lambda: not code_step(page), opts.wait, "the email code"):
                    return make_result("needs_you", f"Timed out waiting for email code on page {step}.", step, ctx, total_f, total_l, total_rl, page)
                page.wait_for_timeout(2000)

            # 5. Review page check
            is_review = (getattr(mod, "is_review", None) or looks_like_review)(page)
            if is_review:
                if total_rl > 0:
                    return make_result("needs_you", f"Reached Review page on page {step}, but {total_rl} required question(s) left blank: needs you.", step, ctx, total_f, total_l, total_rl, page)
                return make_result("ready_to_submit", f"Reached the Review page on page {step}: STOPPED before Submit.", step, ctx, total_f, total_l, total_rl, page)

            hs = [h for h in headings(page) if h][:3]
            print(f"-- page {step}: {' / '.join(hs)[:100]}")
            # v2: (1) wait for the page to finish drawing, (2) the script fills what it already knows (no AI), (3) read the
            # choices of ONLY the boxes still not filled, then stop: asking the AI and pressing Next are not built yet.
            from . import page_list
            _, waited, settled = page_list.wait_ready(page)
            print(f"  page {'settled' if settled else 'NOT settled'} after {waited:.0f}s", flush=True)
            if hasattr(mod, "known_first"):
                mod.known_first(page, ctx)
                _, waited, settled = page_list.wait_ready(page)
            fields = scan(page)
            record(c, key, step, fields)
            tok = NO_AI.set(True)
            try:
                f, l, rl = fill_page(page, ctx, fields, step=step)
            finally:
                NO_AI.reset(tok)
            total_f += f; total_l += l; total_rl += rl
            if hasattr(mod, 'peek'): mod.peek(page, 'after fill_page')
            left_fields = {i["field"] for i in ctx.get("left_items", [])}
            lst = page_list.scrape(page, step, ctx.get("platform", ""), only=left_fields)
            if hasattr(mod, "peek"): mod.peek(page, "after reading leftovers")
            total_f += len(lst["already_filled"])                # boxes whose answer showed on the page after the fill's own read-back missed it
            answers = page_list.ask_ai(lst["boxes"], lst["path"])                    # steps 5 and 6
            applied = page_list.apply_answers(page, lst["boxes"], answers)           # step 7 (never presses Next)
            done = {a["field"] for a in applied if a.get("verified")}
            for a in applied:
                if a.get("verified"):
                    ctx.setdefault("filled_items", []).append({"question": a["question"], "field": a["field"], "value": a["page_shows"],
                                                               "source": "guess: AI answered from your details", "page": step})
            total_f += len(done)
            rest = [r for r in lst["boxes"] if r["field"] not in done]
            ctx["left_items"] = [{"question": r["question"], "field": r["field"], "req": int(r["required"]),
                                  "why": page_list.describe(r), "page": step} for r in rest]
            wrong = [a["question"][:40] for a in applied if not a.get("verified")]
            req_left = [r for r in rest if r["required"]]
            summary = (f"page {step}: script filled {total_f - len(done)} so far, the AI answered {len(done)} here (checked on the page)"
                       + (f"; AI answers that did NOT stick: {wrong}" if wrong else "") + f"; {len(rest)} left on this page")
            if req_left:
                return make_result("needs_you", f"v2 {summary}: {len(req_left)} required box(es) empty ({[r['question'][:40] for r in req_left]}): STOPPED before Next. List: {lst['path']}",
                                   step, ctx, total_f, len(rest), len(req_left), page)
            finder = getattr(mod, "find_next", None) or find_next
            nb, nt = finder(page)
            if not nb:
                return make_result("needs_you", f"v2 {summary}: no Next button found (or the button is Submit): STOPPED. List: {lst['path']}",
                                   step, ctx, total_f, len(rest), 0, page)
            def _heads():                                                 # an "Errors Found" banner is not a new page
                return tuple(h for h in headings(page) if h and not h.lower().startswith("errors found"))[:4]
            before = (page.url, _heads())
            print(f"  step 8: every required box on page {step} holds an answer -> pressing {nt!r}", flush=True)
            nb.click()
            moved = False
            for _ in range(20):                                           # up to 20s for the next page to show
                page.wait_for_timeout(1000)
                if (page.url, _heads()) != before:
                    moved = True
                    break
            if not moved:
                errs = [re.sub(r"\s+", " ", t).strip()[:160] for t in page.locator("[data-automation-id=errorMessage], [data-automation-id=errorHeading], [role=alert], [data-automation-id=errorBanner]").all_inner_texts() if t.strip()][:3]
                if not errs:
                    errs = [re.sub(r"\s+", " ", t)[:200] for t in page.locator("body").inner_text().split("Errors Found")[1:2]]
                return make_result("stuck", f"v2 {summary}: pressed {nt!r} but the page did not change. Page says: {errs or 'nothing'}", step, ctx, total_f, len(rest), 0, page)
            print(f"  page changed -> {' / '.join([h for h in headings(page) if h][:3])[:100]}", flush=True)
            ctx["left_items"] = []                                        # a fresh page: its own leftovers
            continue
            fields = scan(page)
            record(c, key, step, fields)
            f, l, rl = fill_page(page, ctx, fields, step=step)
            total_f, total_l, total_rl = total_f + f, total_l + l, total_rl + rl

            # 6. Check if cover letter was needed and unapproved
            if ctx.get("needed_cover_unapproved"):
                return make_result("needs_you", f"Cover letter is needed for this application but has not been approved in Desk. STOPPED on page {step}.", step, ctx, total_f, total_l, total_rl, page)

            if not fields and step > 1:
                if looks_like_error_page(page):
                    return make_result("error", f"Error page encountered on page {step}: STOPPED.", step, ctx, total_f, total_l, total_rl, page)
                subs = has_submit(page)
                if not subs:
                    return make_result("stuck", f"No form questions or submit button on page {step}: STOPPED.", step, ctx, total_f, total_l, total_rl, page)

            nb, nt = (getattr(mod, "find_next", None) or find_next)(page)
            if nb is None:
                subs = has_submit(page)
                what = f" (button says {subs[0]!r})" if subs else ""
                if not subs and not fields:
                    if looks_like_error_page(page):
                        return make_result("error", f"Error page on page {step}: STOPPED.", step, ctx, total_f, total_l, total_rl, page)
                    return make_result("stuck", f"No form fields or submit button on page {step}: STOPPED.", step, ctx, total_f, total_l, total_rl, page)
                if total_rl > 0:
                    return make_result("needs_you", f"Final page reached{what}, but {total_rl} required question(s) left blank: needs you.", step, ctx, total_f, total_l, total_rl, page)
                if total_f == 0 and total_l > 0 and not is_review:
                    why = "; ".join(sorted({i.get("why", "") for i in ctx.get("left_items", []) if i.get("why")}))[:120]
                    return make_result("needs_you", f"Found {total_l} form box(es) but filled none of them ({why or 'no reason recorded'}): needs you.", step, ctx, total_f, total_l, total_rl, page)
                if total_f == 0 and not is_review:
                    return make_result("needs_you", f"No application form on page ({what.strip() or 'no form questions'}): needs you.", step, ctx, total_f, total_l, total_rl, page)
                return make_result("ready_to_submit", f"Last page reached{what}: STOPPED before Submit.", step, ctx, total_f, total_l, total_rl, page)

            if ctx.get("test"):
                return make_result("ready_to_submit", f"Test mode: page 1 filled, would press {nt!r} next. Nothing sent.", step, ctx, total_f, total_l, total_rl, page)

            # 7. Required questions left check
            if rl:
                return make_result("needs_you", f"{rl} required question(s) left on page {step} with no answer: STOPPED before Next.", step, ctx, total_f, total_l, total_rl, page)

            sig = (page.url, tuple(x["label"] for x in fields))
            if sig == last_sig:
                return make_result("stuck", f"The page did not move on after {nt!r} on page {step}.", step, ctx, total_f, total_l, total_rl, page)
            last_sig = sig
            print(f"  -> pressing {nt!r}")
            try:
                nb.click()
                page.wait_for_timeout(2500)
                if looks_like_error_page(page):
                    return make_result("error", f"Error page encountered after {nt!r} on page {step}: STOPPED.", step + 1, ctx, total_f, total_l, total_rl, page)
                new_sig = (page.url, tuple(x["label"] for x in scan(page)))
                if new_sig == sig:
                    return make_result("stuck", f"The page did not move on after {nt!r} on page {step}.", step, ctx, total_f, total_l, total_rl, page)
            except Exception as ex:
                return make_result("error", f"Could not advance past page {step} ({nt!r}): {ex}", step, ctx, total_f, total_l, total_rl, page)

        return make_result("stuck", f"Stopped after {opts.max_pages} pages.", step, ctx, total_f, total_l, total_rl, page)
    except Exception as ex:
        return make_result("error", f"Unexpected failure during fill: {ex}", step, ctx, total_f, total_l, total_rl, page)


def signature(page):
    try:
        return (page.url, tuple(headings(page)[:4]), len(scan(page)))
    except Exception:
        return (page.url,)


COOKIE_RE = re.compile(r"^(accept( all)?( cookies)?|i accept|allow all( cookies)?|accept and close|i accept( the)? cookie.*|agree and close|got it)$", re.I)


def dismiss_cookies(page):
    """Cookie banners only (OneTrust / buttons saying 'Accept all cookies' etc.). Harmless: no application data."""
    for fr in page.frames:
        try:
            ot = fr.locator("#onetrust-accept-btn-handler:visible, #truste-consent-button:visible, .cc-allow:visible")
            if ot.count():
                ot.first.click()
                page.wait_for_timeout(500)
                return
            loc = fr.locator("button:visible, a[role=button]:visible")
            for i in range(min(loc.count(), 40)):
                t = re.sub(r"\s+", " ", loc.nth(i).inner_text() or "").strip()
                in_banner = lambda: loc.nth(i).evaluate(
                    "e => !!e.closest('[class*=cookie i],[id*=cookie i],[class*=consent i],[id*=consent i],[aria-label*=cookie i]')")
                if COOKIE_RE.match(t) and ("cookie" in t.lower() or in_banner()):
                    loc.nth(i).click()
                    page.wait_for_timeout(500)
                    return
        except Exception:
            pass


def click_text(page, pattern, timeout_ms=0, exclude=None):
    """Click the first visible button/link whose text matches pattern (used only for 'start applying' buttons)."""
    rx = re.compile(pattern, re.I)
    end = time.time() + timeout_ms / 1000
    while True:
        for fr in page.frames:
            try:
                loc = fr.locator("a:visible, button:visible, [role=button]:visible, input[type=button]:visible, input[type=submit]:visible")
                for i in range(min(loc.count(), 150)):
                    b = loc.nth(i)
                    t = re.sub(r"\s+", " ", (b.inner_text() or b.get_attribute("value") or "")).strip()
                    if t and rx.search(t) and len(t) < 60 and not (exclude and re.search(exclude, t, re.I)):
                        b.click()
                        return t
            except Exception:
                pass
        if time.time() >= end:
            return None
        page.wait_for_timeout(700)
