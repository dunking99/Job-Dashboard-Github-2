"""Self-test for Employer Dossiers. Run:  python server.py --selftest   [--root DEST]

No network, no real AI (ai_client.set_fake is used), temporary data only. All expected values below
were typed by hand from the fake data in job_reader/make_fake_data.py, not produced by the code being tested.
Without --root it builds a fake project itself, which needs make_fake_data.py (next to this file or in ../job_reader).
"""
import hashlib
import http.client as hc
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))


class T:
    def __init__(self):
        self.n = self.bad = 0

    def ok(self, name, cond, extra=""):
        self.n += 1
        if not cond:
            self.bad += 1
        print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"   <-- {extra}"))

    def raises(self, name, exc, fn):
        try:
            fn()
        except exc as e:
            self.ok(name, True, str(e))
            return e
        except Exception as e:
            self.ok(name, False, f"raised {type(e).__name__}: {e}")
            return None
        self.ok(name, False, "did not raise")
        return None


def tree_hash(scripts):
    h = hashlib.sha256()
    for base, dirs, files in os.walk(scripts):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(base, f)
            rel = os.path.relpath(p, scripts).replace("\\", "/")
            if rel.startswith("ai/ai.sqlite") or "__pycache__" in rel:
                continue
            h.update(rel.encode())
            with open(p, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


def load_maker():
    for d in (HERE, os.path.join(os.path.dirname(HERE), "job_reader")):
        p = os.path.join(d, "make_fake_data.py")
        if os.path.isfile(p):
            sys.path.insert(0, d)
            spec = importlib.util.spec_from_file_location("make_fake_data", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise SystemExit("make_fake_data.py not found. Run 'python make_fake_data.py DEST' from the job_reader folder, then use --root DEST.")


def run(srv, root=None):
    jc, mt = srv.jc, srv.mt
    t = T()
    tmp = tempfile.mkdtemp(prefix="dossiers_selftest_")
    saved_env = {k: os.environ.get(k) for k in ("FEATURE_DATA_DIR", "AI_DB", "AI_ENV_FILE", "AI_DAILY_LIMIT", "OMNIROUTE_API_KEY")}
    os.environ.pop("OMNIROUTE_API_KEY", None)
    orig_ch = jc.TOOLS["ch"]
    a = None
    try:
        scripts = jc.find_scripts(root, HERE) if root else load_maker().build(os.path.join(tmp, "fake"))
        print("Using project:", scripts)
        os.environ["AI_DB"] = os.path.join(tmp, "ai.sqlite")
        env_file = os.path.join(tmp, "ai.env")
        with open(env_file, "w") as f:
            f.write("OMNIROUTE_API_KEY=test-key\nAI_DAILY_LIMIT=300\n")
        os.environ["AI_ENV_FILE"] = env_file
        os.environ.pop("AI_DAILY_LIMIT", None)
        os.environ["FEATURE_DATA_DIR"] = os.path.join(tmp, "data")
        before = tree_hash(scripts)
        jc.init(scripts, HERE)
        a = jc.load_ai()
        t.ok("ai_client found", a is not None)
        Req = jc.Req
        D = lambda name, **kw: srv.build_dossier(name, **kw)
        body = lambda name, **kw: Req("/x", {}, dict({"name": name}, **kw))

        # ------------------------------------------------ names and company matching (pure)
        t.ok("company key as in the brief", jc.key("Barclays PLC") == "barclays" and jc.key("Smith & Webb LLP") == "smith and webb"
             and jc.key("The Acme Consulting Ltd") == "acme consulting" and jc.key("O\u2019Brien Ltd") == "obrien")
        t.ok("employer kinds", mt.employer_kind("NHS England") == "public body" and mt.employer_kind("Cabinet Office") == "public body"
             and mt.employer_kind("Meridian Policy Institute") == "charity or non-profit" and mt.employer_kind("Siemens AG") == "foreign or overseas firm"
             and mt.employer_kind("Acme Consulting Ltd") == "" and mt.employer_kind("Barclays Bank UK PLC") == "")
        t.ok("industry code groups", mt.sic_group("64191 - Banks") == "Finance & insurance" and mt.sic_group("84110 - General public administration activities") == "Public administration"
             and mt.sic_group("99999 - Dormant Company") == "Dormant" and mt.sic_group("None Supplied") == "")
        t.ok("label vs industry code", mt.labels_agree("Finance", "Finance & insurance") is True and mt.labels_agree("Finance", "Professional services") is False
             and mt.labels_agree("Zzz", "Finance & insurance") is None)
        t.ok("salary parsing keeps annual figures only", mt.parse_salary("\u00a328,000 - \u00a332,000 a year") == (28000.0, 32000.0) and mt.parse_salary("Competitive") is None
             and mt.parse_salary("\u00a315 per hour") is None and mt.parse_salary("\u00a324k") == (24000.0, 24000.0))
        t.ok("name variants are conservative", mt.variant_keys("barclays") == ["barclays", "barclays group", "barclays holdings", "barclays holding", "barclays international", "barclays global"]
             and mt.variant_keys("acme group") == ["acme group", "acme"])
        ids = {"F1": {"text": "Employer name as advertised: X.", "source": "A"}, "F2": {"text": "4 adverts found; 3 look open.", "source": "B"}}
        good, dropped = srv.validate_points([
            {"text": "There are 4 adverts.", "facts": ["F2"]}, {"text": "Founded in 1890.", "facts": ["F2"]}, {"text": "Great culture.", "facts": ["F99"]},
            {"text": "No source.", "facts": []}, "junk", {"text": 5, "facts": ["F1"]}], ids, "text")
        t.ok("AI points: only ones citing real facts with no invented numbers survive", [g["text"] for g in good] == ["There are 4 adverts."] and dropped == 5, f"{good} {dropped}")
        t.ok("AI points: a non-list reply gives nothing", srv.validate_points("evil", ids, "text") == ([], 0))
        t.ok("AI questions must end with ?", srv.validate_points([{"q": "Not a question", "facts": ["F1"]}], ids, "q", need_q=True)[1] == 1)

        # ------------------------------------------------ before the index exists: quick mode
        t.ok("12 sources, 5 found", len(jc.sources()) == 12 and sum(1 for s in jc.sources().values() if s["exists"]) == 5)
        t.ok("index not built yet", srv.index_info()["built"] is False)
        r = srv.search_employers("barclays")
        t.ok("quick-mode search (scores only) finds Barclays, name variants merged",
             r["mode"] == "quick" and [(x["ekey"], x["n"]) for x in r["results"]] == [("barclays", 4), ("barclays bank", 1)], str(r))
        q = D("Barclays")
        t.ok("quick-mode dossier works and says so", q["index"]["mode"] == "quick" and q["stats"]["total"] == 4 and "Quick mode" in q["index"]["note"])

        # ------------------------------------------------ building the index
        srv.build_index(False)
        info = srv.index_info()
        t.ok("index built: 17 adverts from 5 databases, nothing stale", info["built"] and info["total"] == 17 and info["stale"] == [] and info["missing"] == [] and srv.BUILD["error"] == "", str(info))
        srv.build_index(True)
        t.ok("a second update does nothing when nothing changed", srv.BUILD["total"] == 0)
        r = srv.search_employers("acme")
        t.ok("full search finds Acme with all 4 adverts", r["mode"] == "full" and (r["results"][0]["ekey"], r["results"][0]["n"]) == ("acme consulting", 4), str(r))
        t.ok("search inside a name", [x["ekey"] for x in srv.search_employers("webb")["results"]] == ["smith and webb"])

        # ------------------------------------------------ Acme
        d = D("Acme Consulting")
        s = d["stats"]
        t.ok("Acme: 4 adverts, 3 open, 1 closed", (s["total"], s["open"], s["closed"]) == (4, 3, 1), str(s["total"]))
        t.ok("Acme: by source", [(x["site"], x["n"], x["open"]) for x in s["by_source"]] == [("indeed", 3, 2), ("adzuna", 1, 1)], str(s["by_source"]))
        t.ok("Acme: 3 distinct roles, 1 duplicate marked", s["unique"] == 3 and s["dups_marked"] == 1)
        ads = {a_["job_id"]: a_ for a_ in d["ads"]}
        t.ok("Acme: same title and place across sources is marked", ads["ind-1001"]["twin_n"] == 1 and ads["greenhouse:acme:4940752101"]["twin_n"] == 1 and ads["ind-1002"]["twin_n"] == 0)
        t.ok("Acme: closed advert says why", ads["ind-1003"]["open"] is False and ads["ind-1003"]["why_closed"] == "closing date has passed")
        t.ok("Acme: unsafe link removed, advert with no closing date stays open", ads["ind-1002"]["url"] == "" and ads["ind-1002"]["open"])
        t.ok("Acme: salaries seen (one figure) and sector labels", s["with_figures"] == 1 and s["salary_range"] == [28000.0, 32000.0] and d["sector"]["top"] == "Finance"
             and d["sector"]["labels"][0] == {"name": "Finance", "n": 3})
        t.ok("Acme: colon-id advert has my saved job and tracker status", ads["greenhouse:acme:4940752101"]["saved"] and ads["greenhouse:acme:4940752101"]["status"] == "interview"
             and d["mine"]["saved"] == 1 and d["mine"]["tracked"] == {"interview": 1, "to do": 1}, str(d["mine"]))
        t.ok("Acme: unscored advert would show 'not scored', scored ones show scores", ads["ind-1001"]["scored"] and ads["ind-1001"]["score"] == 82)
        c = d["company"]
        t.ok("Acme: matched to the one active exact-name company, but only medium confidence because the sector label disagrees",
             c["decision"] == "matched" and c["record"]["number"] == "01234567" and c["confidence"] == "medium", str(c["decision"]) + str(c["confidence"]))
        t.ok("Acme: look-alike group and services companies are alternatives, not the match", {x["number"] for x in c["alternatives"]} == {"07654321", "08888888"})
        t.ok("Acme: sector cross-check says labels do not fit", "does not fit" in d["sector"]["note"])
        r = d["reader"]
        t.ok("Acme: what the Job Reader found", r["n"] == 2 and r["sponsorship"] == {"offered": 0, "not offered": 1, "not stated": 1} and [w["type"] for w in r["warnings"]] == ["commission_only"] and r["years"] == [2, 2, 1], str(r.get("sponsorship")))
        act = d["activity"]
        t.ok("Acme: activity by month, with the short-history warning", [m["month"] for m in act["months"]] == ["2025-01", "2025-02", "2025-03"] and act["note"].startswith("History is short")
             and "2025-01-06" in act["note"], act["note"])
        qs_ = [x["q"] for x in d["questions_to_ask"]]
        t.ok("Acme: questions to ask are worked out from the facts",
             any(x.startswith("What is the starting salary band") for x in qs_) and any(x.startswith("Do you sponsor visas") for x in qs_) and any(x.startswith("How much of the pay") for x in qs_), str(qs_))

        # ------------------------------------------------ Barclays and name variants
        d = D("BARCLAYS PLC")
        s = d["stats"]
        t.ok("Barclays: name variants merged (Barclays / BARCLAYS PLC), 'Barclays Bank UK PLC' kept out", d["employer"]["ekey"] == "barclays" and s["total"] == 4)
        t.ok("Barclays: closed by the lifecycle tracker, copies counted", s["open"] == 3 and s["closed"] == 1 and s["unique"] == 2 and s["dups_marked"] == 2)
        t.ok("Barclays: the longer name is offered as 'possibly the same'", [x["ekey"] for x in d["employer"]["related"]] == ["barclays bank"])
        t.ok("Barclays: matched with high confidence", d["company"]["decision"] == "matched" and d["company"]["record"]["number"] == "00048839" and d["company"]["confidence"] == "high")
        t.ok("Barclays: advert with no description is flagged", [x["has_desc"] for x in d["ads"] if x["job_id"] == "ef-1"] == [False])
        srv.api_alias(body("Barclays", akey="barclays bank", mode="include"))
        t.ok("including a variant adds its adverts", D("Barclays")["stats"]["total"] == 5)
        srv.api_alias(body("Barclays", akey="barclays bank", mode="reset"))
        t.ok("and removing it takes them out again", D("Barclays")["stats"]["total"] == 4)
        t.raises("a badly formed variant is refused", jc.HttpError, lambda: srv.api_alias(body("Barclays", akey="Barclays Bank", mode="include")))

        # ------------------------------------------------ look-alikes and difficult employers
        d = D("Northwind Traders")
        c = d["company"]
        t.ok("Northwind: two active companies share the name, so nothing is chosen", d["stats"]["total"] == 2 and c["decision"] == "possible" and c["record"] is None and "2 active" in c["reasons"][0], str(c["reasons"]))
        t.ok("Northwind: Leeds one ranked first (adverts are in Leeds); the look-alike 'Trading' is NOT offered",
             c["alternatives"][0]["number"] == "00111111" and "00333333" not in {x["number"] for x in c["alternatives"]})
        t.ok("Northwind Trading is matched exactly, not confused with Traders", D("Northwind Trading")["company"]["record"]["number"] == "00333333")
        c = D("NHS England")["company"]
        t.ok("NHS England: public body, nothing auto-matched even though a company has the same name", c["kind"] == "public body" and c["decision"] == "possible" and c["record"] is None)
        c = D("Cabinet Office")["company"]
        t.ok("Cabinet Office: no company record, said plainly", c["decision"] == "none" and c["record"] is None and c["kind"] == "public body")
        c = D("Zenith Dynamics")["company"]
        t.ok("Zenith: only a dissolved company has the name, so none is chosen", c["decision"] == "possible" and c["record"] is None and "not active" in c["reasons"][0])
        c = D("Meridian Policy Institute")
        t.ok("Meridian: charity-like name is only a suggestion; po-2 closed by job_order", c["company"]["kind"] == "charity or non-profit" and c["company"]["record"] is None
             and (c["stats"]["open"], c["stats"]["closed"]) == (1, 1))
        d = D("Smith & Webb LLP")
        t.ok("Smith & Webb: ampersand handled, markup in the title is returned as plain text for the page to escape",
             d["stats"]["total"] == 1 and d["ads"][0]["title"] == "Trainee <i>Accountant</i> & Co" and d["company"]["record"]["number"] == "OC300001")
        t.ok("an employer with no adverts still gives a page", D("Nobody At All Ltd")["stats"]["total"] == 0)

        # ------------------------------------------------ my corrections are remembered
        srv.api_company_choose(body("Northwind Traders", ckey="northwind traders", number="00222222"))
        c = D("NORTHWIND TRADERS LTD")["company"]
        t.ok("chosen record is remembered (even under a variant spelling)", c["decision"] == "chosen" and c["record"]["number"] == "00222222" and c["confidence"] == "you")
        t.raises("choosing a number that is not in the file is refused", jc.HttpError, lambda: srv.api_company_choose(body("Northwind Traders", ckey="northwind traders", number="99999999")))
        t.raises("choosing a real number under the wrong name key is refused", jc.HttpError, lambda: srv.api_company_choose(body("Northwind Traders", ckey="barclays", number="00222222")))
        srv.api_company_none(body("Acme Consulting"))
        c = D("Acme Consulting")["company"]
        t.ok("'no company record' is remembered", c["decision"] == "user_none" and c["record"] is None)
        srv.api_company_reset(body("Acme Consulting"))
        t.ok("forgetting my choice goes back to the automatic match", D("Acme Consulting")["company"]["decision"] == "matched")
        res = srv.api_ch_search(Req("/x", {"q": "Northwind Traders"}, {}))
        t.ok("Companies House search by exact name", res["available"] and sorted(x["number"] for x in res["results"]) == ["00111111", "00222222"])

        # ------------------------------------------------ Companies House file missing
        jc.TOOLS["ch"] = ("no_such_companies_house.sqlite",)
        d = D("Barclays")
        t.ok("CH missing: page still full of adverts, company section says why", d["stats"]["total"] == 4 and d["company"]["decision"] == "unavailable" and d["company"]["available"] is False)
        t.ok("CH missing: my saved choice still shows (saved copy)", D("Northwind Traders")["company"]["decision"] == "chosen" and D("Northwind Traders")["company"]["record"]["number"] == "00222222")
        t.ok("CH missing: search says unavailable", srv.api_ch_search(Req("/x", {"q": "x"}, {}))["available"] is False)
        t.raises("CH missing: choosing is refused politely", jc.HttpError, lambda: srv.api_company_choose(body("Barclays", ckey="barclays", number="00048839")))
        jc.TOOLS["ch"] = orig_ch

        # ------------------------------------------------ notes, pinning
        srv.api_notes(body("Acme Consulting", notes="Called HR on Monday", questions="Ask about rotations"))
        srv.api_pin(body("Acme Consulting", pinned=True))
        d = D("Acme Consulting")
        t.ok("my notes and pin are saved", d["mine"]["notes"] == "Called HR on Monday" and d["mine"]["questions"] == "Ask about rotations" and d["mine"]["pinned"])
        home = srv.api_home(Req("/x", {}, {}))
        t.ok("home lists pinned employer and recent notes", [p["name"] for p in home["pinned"]] == ["Acme Consulting"] and [p["name"] for p in home["recent"]] == ["Acme Consulting"])

        # ------------------------------------------------ AI off
        off = os.path.join(tmp, "off.env")
        open(off, "w").write("")
        os.environ["AI_ENV_FILE"] = off
        d = srv.api_dossier(Req("/x", {"name": "Acme Consulting"}, {}))
        t.ok("AI off: dossier works and says AI is off", d["ai"]["ready"] is False and d["stats"]["total"] == 4)
        t.raises("AI off: summary button gives a clear refusal", jc.HttpError, lambda: srv.api_ai_summary(body("Acme Consulting")))
        os.environ["AI_ENV_FILE"] = env_file

        # ------------------------------------------------ AI briefing with a pretend model
        calls = []

        def fake(prompt, system):
            calls.append(prompt)
            if "TASK: summary" in prompt:
                return json.dumps({"points": [{"text": "There are 4 adverts, 3 of them open.", "facts": ["F2"]}, {"text": "It was founded in 1890.", "facts": ["F2"]},
                                              {"text": "It has a great culture.", "facts": ["F99"]}, {"text": "No sources cited.", "facts": []}, "junk"]})
            return json.dumps({"questions": [{"q": "What would a typical week look like?", "why": "Roles are analyst jobs.", "facts": ["F3"]},
                                             {"q": "Not a question", "why": "x", "facts": ["F3"]}, {"q": "Tell me about 1999?", "why": "", "facts": ["F3"]}],
                               "fit": [{"text": "You want finance roles.", "facts": ["P1"]}]})
        a.set_fake(fake)
        pack = srv.facts_pack(D("Acme Consulting", light=True))
        t.ok("facts are numbered and say where they came from", pack[0]["id"] == "F1" and pack[1]["id"] == "F2" and all(f["source"] for f in pack))
        t.ok("facts include the matched company record", any("number 01234567" in f["text"] and f["source"] == "Companies House file" for f in pack))
        t.ok("my notes are not in the facts unless I ask", not any(f["id"].startswith("P") for f in pack))
        out = srv.ai_briefing("Acme Consulting", False, False)
        t.ok("briefing used exactly 2 AI requests", len(calls) == 2)
        t.ok("only the well-founded point survived; 4 dropped", [p["text"] for p in out["points"]] == ["There are 4 adverts, 3 of them open."] and out["dropped"]["points"] == 4, str(out["dropped"]))
        t.ok("each point says what it came from", out["points"][0]["sources"] == ["Job adverts in your databases"] and out["points"][0]["facts"] == ["F2"])
        t.ok("interview questions kept only if real questions with no invented figures", [q_["text"] for q_ in out["questions"]] == ["What would a typical week look like?"] and out["dropped"]["questions"] == 2)
        t.ok("'why you might fit' is ignored when I did not send my text", out["fit"] == [])
        t.ok("my notes were not sent", not any("Called HR" in c_ for c_ in calls))
        srv.ai_briefing("Acme Consulting", True, False)
        t.ok("my notes are sent only when I tick the box", any("Called HR on Monday" in c_ for c_ in calls[2:]))
        d = srv.api_dossier(Req("/x", {"name": "Acme Consulting"}, {}))
        t.ok("saved briefing is shown without calling the AI again", d["ai_cached"] is not None and len(calls) == 4)
        srv.api_company_none(body("Acme Consulting"))
        t.ok("briefing is marked out of date when the facts change", srv.api_dossier(Req("/x", {"name": "Acme Consulting"}, {}))["ai_cached"]["stale"] is True)
        srv.api_company_reset(body("Acme Consulting"))
        n = len(calls)
        pv = srv.api_facts(Req("/x", {"name": "Acme Consulting", "notes": "1"}, {}))
        t.ok("'show what will be sent' sends nothing", len(calls) == n and any(f["id"] == "P2" for f in pv["facts"]))

        for bad in ["", "not json at all", '{"points": "x"}', "[1]"]:
            a.set_fake(lambda p, s, bad=bad: bad)
            t.raises(f"bad AI reply {bad!r} gives a clear error, not a crash", jc.HttpError, lambda: srv.ai_briefing("Barclays", False, False))

        def half(prompt, system):
            if "TASK: summary" in prompt:
                return json.dumps({"points": [{"text": "There are 4 adverts.", "facts": ["F2"]}]})
            return ""
        a.set_fake(half)
        out = srv.ai_briefing("Barclays", False, False)
        t.ok("if only the questions step fails, the summary is kept", len(out["points"]) == 1 and out["questions"] == [] and out["question_error"] != "")

        def limit_second(prompt, system):
            if "TASK: summary" in prompt:
                return json.dumps({"points": [{"text": "There are 2 adverts.", "facts": ["F2"]}]})
            raise a.AILimit("daily limit of 2 AI requests reached")
        a.set_fake(limit_second)
        out = srv.ai_briefing("Meridian Policy Institute", False, False)
        t.ok("daily limit mid-way keeps what was done", len(out["points"]) == 1 and "limit" in out["question_error"])

        def limit_first(prompt, system):
            raise a.AILimit("daily limit of 2 AI requests reached")
        a.set_fake(limit_first)
        e = t.raises("daily limit at the start gives HTTP 429", jc.HttpError, lambda: srv.ai_briefing("Smith & Webb LLP", False, False))
        t.ok("  with a plain message", e is not None and e.code == 429 and "limit" in e.message)
        a.set_fake(None)
        os.environ["AI_DAILY_LIMIT"] = "2"
        s_ = a.settings()
        a._reserve(s_, "selftest")
        a._reserve(s_, "selftest")
        t.raises("ai_client itself refuses the 3rd request over a limit of 2", a.AILimit, lambda: a._reserve(s_, "selftest"))
        t.raises("briefing will not start at the limit", jc.HttpError, lambda: srv.ai_briefing("Acme Consulting", False, False))
        os.environ.pop("AI_DAILY_LIMIT", None)

        # ------------------------------------------------ web server, safety, pages
        server = jc.make_server(0, srv.ROUTES, srv.STATIC, srv.PAGES)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def call(method, path, payload=None, headers=None):
            c_ = hc.HTTPConnection("127.0.0.1", port, timeout=20)
            hd, data = dict(headers or {}), None
            if payload is not None:
                data = json.dumps(payload)
                hd.setdefault("Content-Type", "application/json")
            c_.request(method, path, body=data, headers=hd)
            r_ = c_.getresponse()
            raw = r_.read()
            c_.close()
            try:
                return r_.status, json.loads(raw), raw
            except ValueError:
                return r_.status, None, raw
        s_, j, _ = call("GET", "/api/health")
        t.ok("/api/health", s_ == 200 and j == {"ok": True, "key": "dossiers"})
        s_, j, _ = call("GET", "/api/summary")
        t.ok("/api/summary has 4 cards with the right numbers", [c_["title"] for c_ in j["cards"]] == ["Pinned employers", "Dossiers with notes", "Search index", "Company records chosen"]
             and [c_["value"] for c_ in j["cards"]] == ["1", "1", "17", "1"], str(j))
        s_, _, raw = call("GET", "/company?name=Acme%20Consulting")
        t.ok("company page opens by link", s_ == 200 and b"Employer Dossiers" in raw)
        s_, j, _ = call("GET", "/api/dossier?name=Acme%20Consulting")
        t.ok("dossier API works over HTTP", s_ == 200 and j["stats"]["total"] == 4)
        s_, j, _ = call("GET", "/api/dossier")
        t.ok("missing name is a clear 400", s_ == 400)
        s_, _, _ = call("GET", "/static/../server.py")
        t.ok("path traversal refused", s_ == 404)
        s_, _, _ = call("POST", "/api/notes", {"name": "Acme", "notes": "x"}, {"Origin": "http://evil.example"})
        t.ok("POST from another website refused", s_ == 403)
        s_, _, _ = call("POST", "/api/notes", {"name": "Acme", "notes": "x"}, {"Host": "evil.example"})
        t.ok("POST with a wrong Host refused", s_ == 403)
        s_, _, _ = call("GET", "/api/home", None, {"Host": "evil.example"})
        t.ok("GET with a wrong Host refused", s_ == 403)
        s_, _, _ = call("POST", "/api/notes", {"name": "Acme", "notes": "x"}, {"Sec-Fetch-Site": "cross-site"})
        t.ok("cross-site POST without Origin refused", s_ == 403)
        s_, _, _ = call("POST", "/api/notes", None, {"Content-Type": "text/plain"})
        t.ok("POST that is not JSON refused", s_ == 415)
        s_, _, _ = call("POST", "/api/notes", {"name": "Acme Consulting", "notes": "Called HR on Monday", "questions": ""}, {"Origin": f"http://127.0.0.1:{port}"})
        t.ok("POST from this app's own page accepted", s_ == 200)
        s_, _, _ = call("GET", "/api/company/none?name=Acme")
        t.ok("actions cannot be done with a plain link (GET)", s_ == 404)
        server.shutdown()

        # ------------------------------------------------ read-only databases unchanged
        t.ok("every database that is only read is byte-for-byte unchanged", before == tree_hash(scripts))
    finally:
        jc.TOOLS["ch"] = orig_ch
        if a:
            a.set_fake(None)
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{t.n - t.bad} of {t.n} checks passed" + ("" if not t.bad else f"; {t.bad} FAILED"))
    return 1 if t.bad else 0
