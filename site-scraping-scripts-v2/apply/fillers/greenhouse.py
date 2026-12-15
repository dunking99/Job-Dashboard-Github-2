"""Greenhouse (boards.greenhouse.io / custom greenhouse job boards).
Public form: question list from Greenhouse page API or HTML; one page; never submits.
"""
import json
import os
import re

import apply
from . import engine

NAME, ACCOUNT = "Greenhouse", False
ONE_PAGE = True


def form_url(url):
    """Ensure we hit the application form fragment if present."""
    if not url:
        return ""
    clean = url.split("?")[0].rstrip("/")
    # If it's a job page without #app or #application, return clean url
    return url


def start(page, ctx):
    """If the application form is hidden or below the fold, click Apply to open it."""
    try:
        # If the page already has form boxes, click nothing
        if len(engine.scan(page)) > 0:
            return
        if page.locator("input:visible, select:visible, textarea:visible").count() > 0:
            return
        btn = page.locator("button:has-text('Apply'), a:has-text('Apply'), [data-mapped-element*=apply]:visible").first
        if btn.count():
            btn.click()
            page.wait_for_timeout(1500)
    except Exception:
        pass


def fill_hook(page, f, ctx):
    """Preserve all Greenhouse-proven behavior:
    - location picker with React-Select suggestions
    - searchable drop-downs (React-Select)
    - tick-box lists (multichoice with name=field)
    - file upload for CV / cover letter
    """
    field = f.get("field") or f.get("name") or ""
    kind = f.get("kind") or ""
    c, me, key, comp = ctx.get("c"), ctx.get("me", {}), ctx.get("key", ""), ctx.get("comp", "")
    lbl = (f.get("label") or "").lower()
    fld = (f.get("field") or f.get("name") or "").lower()

    # 1. Location picker
    is_loc = False
    if "relocation" not in lbl and "relocation" not in fld:
        if kind == "location" or fld == "candidate-location" or f.get("name") == "candidate-location":
            is_loc = True
        elif fld in ("location", "candidate_location") and ("city" in lbl or lbl in ("location", "location (city)", "candidate location", "your location")):
            is_loc = True
        else:
            try:
                el_chk = engine.el(f)
                if el_chk.count():
                    chk_id = el_chk.first.get_attribute("id") or ""
                    if chk_id == "candidate-location" or "candidate-location" in chk_id:
                        is_loc = True
            except Exception:
                pass

    if is_loc:
        el = page.locator("#candidate-location, [id*='candidate-location']").first
        if el.count() == 0:
            e_gen = engine.el(f)
            if e_gen.count():
                el = e_gen
        if el.count() == 0:
            print(f"  !  no location box found for {field}")
            return False

        ans, src = engine.answer(c, me, key, comp, field, f["label"], "text")
        if not ans:
            ans = me.get("city") or me.get("location") or ""
            src = "applicant.json" if ans else src
        if not ans:
            print(f"  -  no city in profile for {f['label']}: left for you")
            return False

        tag = apply.answer_tag(ans, src)
        ctx["last_hook_tag"] = tag
        country_target = engine.norm(me.get("country") or "united kingdom")

        el.click()
        el.fill(str(ans))
        page.wait_for_timeout(1500)

        opts_now = page.locator("[id^=react-select-candidate-location-option], [id^=react-select][role=option]:visible, .select__option:visible, [id^=react-select-candidate-location-option]:visible")
        picked = False
        for i in range(opts_now.count()):
            t = opts_now.nth(i).inner_text()
            if country_target in engine.norm(t) or engine.norm(t).endswith(" uk"):
                opts_now.nth(i).click()
                page.wait_for_timeout(300)
                picked = True
                break

        shown = el.evaluate("e => (e.closest('.select__control, [class*=control]') || e.parentElement).innerText || ''")
        if country_target in engine.norm(shown) or picked:
            print(f"  ok city chosen: {shown.strip() or str(ans)}")
            return True

        print(f"  !  no {country_target} suggestion for {ans!r}: left for you")
        el.fill("")
        return False

    # 2. Searchable drop-down (React-Select / custom select)
    if kind in ("choice", "combo") and not f.get("group"):
        # Check if this element is inside a React-Select control or is a combobox
        is_react = False
        try:
            el_el = engine.el(f)
            tag = el_el.evaluate("e => e.tagName.toLowerCase()")
            is_react = tag != "select" and bool(
                el_el.evaluate("e => !!(e.closest('[class*=select__control], [class*=Select]') || e.id.startsWith('react-select') || e.getAttribute('role') === 'combobox')")
            )
        except Exception:
            is_react = False

        if is_react:
            ans, src = engine.answer(c, me, key, comp, field, f["label"], "choice", f.get("opts"))
            if not ans:
                return False

            opts = f.get("opts") or []
            if not opts and c and key:
                r_opts = c.execute(
                    "select options from questions where key=? and options is not null and options != '[]' and options != '' "
                    "and (field=? or label=?) order by (field=?) desc limit 1",
                    (key, field, f["label"], field)
                ).fetchone()
                if r_opts and r_opts[0]:
                    try:
                        opts = json.loads(r_opts[0])
                    except Exception:
                        pass

            el_el = engine.el(f)
            opened = False
            if not opts:
                try:
                    el_el.click()
                    opened = True
                    page.wait_for_timeout(350)
                    opts = [t.strip() for t in page.locator(".select__option:visible, [id^=react-select][role=option]:visible, [role=option]:visible").all_inner_texts() if t.strip()]
                except Exception:
                    pass

            opt, exact = engine.pick_option(ans, opts) if opts else (ans, True)
            if not opt and len(opts) == 1 and apply.is_agreement(f["label"], "choice", opts):
                opt, exact = opts[0], True   # a consent dropdown whose only choice is its own wording
            if not opt:
                print(f"  !  {ans!r} is not one of the choices: {opts[:8]}")
                try:
                    el_el.press("Escape")
                except Exception:
                    pass
                return False

            tag = apply.answer_tag(ans, src)
            ctx["last_hook_tag"] = tag

            if not opened:
                try:
                    el_el.click()
                    page.wait_for_timeout(350)
                except Exception:
                    pass

            menu = page.locator(".select__option:visible, [id^=react-select][role=option]:visible, [role=option]:visible")
            pick = None
            for i in range(menu.count()):
                if engine.norm(menu.nth(i).inner_text()) == engine.norm(opt):
                    pick = menu.nth(i)
                    break

            if pick is None:
                # Try typing opt to filter or reveal dynamic options
                try:
                    el_el.fill(opt)
                    page.wait_for_timeout(400)
                    menu = page.locator(".select__option:visible, [id^=react-select][role=option]:visible, [role=option]:visible, [id^=react-select], .select__option")
                    for i in range(menu.count()):
                        if engine.norm(menu.nth(i).inner_text()) == engine.norm(opt):
                            pick = menu.nth(i)
                            break
                except Exception:
                    pass

            if pick is None:
                # Substring/prefix fallback
                for i in range(menu.count()):
                    t = engine.norm(menu.nth(i).inner_text())
                    no = engine.norm(opt)
                    if no == t or t.startswith(no) or no in t:
                        pick = menu.nth(i)
                        break

            if pick is None:
                print(f"  !  {opt!r} not offered in the list on the page: left for you")
                try:
                    el_el.fill("")
                    el_el.press("Escape")
                except Exception:
                    pass
                return False

            try:
                pick.click(timeout=3000)
            except Exception:
                try:
                    pick.click(force=True, timeout=2000)
                except Exception:
                    pick.dispatch_event("click")
            page.wait_for_timeout(300)
            if not exact:
                print(f"  ?  chose {opt!r} for your answer {ans!r}: check it")
            return True

    # 3. Multichoice tick boxes with name=field
    if kind == "multichoice" and f.get("opts"):
        ans, src = engine.answer(c, me, key, comp, field, f["label"], "multichoice", f["opts"])
        if not ans:
            return False
        boxes = page.locator(f"input[type=checkbox][name='{field}']")
        if boxes.count() == 0:
            return None  # Let generic engine handle it
        done = 0
        for w in [s.strip() for s in str(ans).split(";") if s.strip()]:
            opt, exact = engine.pick_option(w, f["opts"])
            if not opt:
                print(f"  !  {w!r} is not one of the ticks: {f['opts'][:8]}")
                continue
            for i in range(boxes.count()):
                b = boxes.nth(i)
                label_txt = b.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : '') || (e.parentElement ? e.parentElement.innerText : '') || ''")
                if engine.norm(label_txt) == engine.norm(opt):
                    b.check(force=True)
                    done += 1
                    if not exact:
                        print(f"  ?  ticked {opt!r} for your answer {w!r}: check it")
        return done > 0

    return None
