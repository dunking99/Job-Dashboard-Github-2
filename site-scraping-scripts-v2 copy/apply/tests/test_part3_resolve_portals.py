import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
APPLY_DIR = HERE.parent
sys.path.insert(0, str(APPLY_DIR))

import resolve_portals  # noqa: E402

resolve_portals.DELAY = 0  # no sleep in unit tests

SAMPLES_PATH = Path("/tmp/arena-coding-uploads/link_samples.json")


class FakeResponse:
    def __init__(self, url, status_code=200, text="", history=None):
        self.url = url
        self.status_code = status_code
        self.text = text
        self.history = history or []


class FakeSession:
    def __init__(self, routes=None):
        self.routes = routes or {}

    def get(self, url, timeout=25, allow_redirects=True):
        if url in self.routes:
            return self.routes[url]
        for k, v in self.routes.items():
            if k in url:
                return v
        return FakeResponse(url, status_code=200, text="")


def load_samples():
    if SAMPLES_PATH.exists():
        with open(SAMPLES_PATH) as f:
            return json.load(f)
    return {}


def test_workable_linkout_url_offline_no_request():
    """Workable raw linkoutUrl is the employer link when present. No request needed."""
    samples = load_samples()
    items = samples.get("workable", [])
    if items:
        item = items[0]
        job = {
            "site": "workable",
            "job_id": item["job_id"],
            "job_url": item["job_url"],
            "apply_url": item["apply_url"],
            "raw": item.get("raw_links"),
            "desc": "",
        }
    else:
        job = {
            "site": "workable",
            "job_id": "workable:uk:14a6bec8",
            "job_url": "https://jobs.workable.com/view/3xUAkVnsAQr81kjYHVMSJW",
            "apply_url": "https://jobs.workable.com/view/3xUAkVnsAQr81kjYHVMSJW",
            "raw": {"linkoutUrl": "https://careers.nomura.com/Nomura/job/London-XVA/1398971200/"},
            "desc": "",
        }

    fin, plat, how, err = resolve_portals.resolve(job)
    assert "careers.nomura.com" in fin
    assert plat == resolve_portals.EMPLOYER or plat != "Workable"
    assert "Workable linkoutUrl" in how
    assert err == ""


def test_targetjobs_doubleclick_decode_offline():
    """TARGETjobs ad.doubleclick links carrying destination inside query are decoded offline with no request."""
    url = (
        "https://ad.doubleclick.net/ddm/clk/609407793;416792755;a?"
        "https://www.enterprisemobility.co.uk/en/careers/job.html/565544?utm_source=targetjobs.co.uk"
    )
    job = {
        "site": "targetjobs",
        "job_id": "test-tj-1",
        "job_url": "https://targetjobs.co.uk/jobs/placement-244117",
        "apply_url": url,
        "raw": {},
        "desc": "",
    }
    fin, plat, how, err = resolve_portals.resolve(job)
    assert fin.startswith("https://www.enterprisemobility.co.uk/")
    assert plat == resolve_portals.EMPLOYER
    assert "TARGETjobs ad link destination" in how
    assert err == ""


def test_targetjobs_doubleclick_without_destination_requires_request():
    """TARGETjobs ad.doubleclick without destination URL in query goes to request step."""
    url = "https://ad.doubleclick.net/ddm/clk/646115365;452286704;k;gdpr=${GDPR}"
    job = {
        "site": "targetjobs",
        "job_id": "test-tj-2",
        "job_url": "https://targetjobs.co.uk/jobs/solicitor-apprenticeship-261723",
        "apply_url": url,
        "raw": {},
        "desc": "",
    }
    fin_off, plat_off, how_off = resolve_portals.offline("targetjobs", job)
    assert how_off == "todo:request ad link"


def test_prospects_redirect_block_data_url():
    """Prospects apply_url returns 200; employer link is in data-url on redirect-block."""
    samples = load_samples()
    items = samples.get("prospects", [])
    if items:
        p0 = items[0]
        p0_html = (p0.get("apply_hop", {}).get("forwarding_snippets") or [""])[0]
        apply_url = p0["apply_url"]
        job_url = p0["job_url"]
        jid = p0["job_id"]
    else:
        jid = "2707754"
        job_url = f"https://www.prospects.ac.uk/graduate-jobs/job-{jid}"
        apply_url = f"https://www.prospects.ac.uk/redirect/job/apply/{jid}"
        p0_html = (
            '<div data-url="https://rollsroyce.wd3.myworkdayjobs.com/Apprentice/job/Washington/'
            'Supply-Chain-Management_JR6162373" class="redirect-block text-center">'
        )

    sess = FakeSession({apply_url: FakeResponse(apply_url, 200, p0_html)})
    job = {
        "site": "prospects",
        "job_id": jid,
        "job_url": job_url,
        "apply_url": apply_url,
        "raw": {},
        "desc": "",
    }
    fin, plat, how, err = resolve_portals.resolve(job, sess)
    assert "rollsroyce.wd3.myworkdayjobs.com" in fin
    assert plat == "Workday"
    assert "Prospects redirect-block data-url" in how
    assert err == ""


def test_gradcracker_meta_refresh():
    """Gradcracker job page links to /out/... which returns 200 with meta http-equiv='refresh' holding employer link."""
    samples = load_samples()
    items = samples.get("gradcracker", [])
    if items:
        g0 = items[0]
        page_html = "\n".join(g0.get("job_page", {}).get("apply_markup", []))
        out_html = "\n".join(g0.get("apply_hop", {}).get("forwarding_snippets", []))
        job_url = g0["job_url"]
        out_url = g0.get("apply_hop", {}).get("chain", [{}])[0].get("url")
        jid = g0["job_id"]
    else:
        jid = "82569"
        job_url = f"https://www.gradcracker.com/hub/409/arcadis/graduate-job/{jid}/electrical-engineer"
        out_url = f"https://www.gradcracker.com/out/409/{jid}/token-123"
        page_html = f'<a href="{out_url}" class="js__apply-button">Apply online now</a>'
        out_html = (
            '<html><head><meta http-equiv="refresh" '
            'content="0;url=\'https://jobs.arcadis.com/careers/job/563671532970659?utm_source=gradcracker&amp;utm_medium=jobboard\'" />'
            "</head></html>"
        )

    sess = FakeSession({
        job_url: FakeResponse(job_url, 200, page_html),
        out_url: FakeResponse(out_url, 200, out_html),
    })
    job = {
        "site": "gradcracker",
        "job_id": jid,
        "job_url": job_url,
        "apply_url": job_url,
        "raw": {},
        "desc": "",
    }
    fin, plat, how, err = resolve_portals.resolve(job, sess)
    assert "jobs.arcadis.com" in fin
    assert plat == resolve_portals.EMPLOYER
    assert "Gradcracker meta refresh" in how
    assert "&amp;" not in fin
    assert err == ""


def test_gradfind_to_employer_and_adzuna():
    """Gradfind apply link with data-anon-apply goes to employer or Adzuna."""
    samples = load_samples()
    items = samples.get("gradfind", [])

    # Case 1: Gradfind to employer Personio
    if len(items) > 1:
        gf1 = items[1]
        html_personio = "\n".join(gf1.get("job_page", {}).get("apply_markup", []))
        job_url1 = gf1["job_url"]
        jid1 = gf1["job_id"]
    else:
        jid1 = "36821"
        job_url1 = f"https://gradfind.co.uk/jobs/{jid1}"
        html_personio = (
            f'<a href="https://quantummotion.jobs.personio.com/job/2853487" data-anon-apply="{jid1}" class="btn-primary">'
            "Apply on Quantum Motion's site</a>"
        )

    sess1 = FakeSession({job_url1: FakeResponse(job_url1, 200, html_personio)})
    job1 = {
        "site": "gradfind",
        "job_id": jid1,
        "job_url": job_url1,
        "apply_url": "_unknown_",
        "raw": {},
        "desc": "",
    }
    fin1, plat1, how1, err1 = resolve_portals.resolve(job1, sess1)
    assert "quantummotion.jobs.personio.com" in fin1
    assert plat1 == "Personio"
    assert "Gradfind data-anon-apply" in how1

    # Case 2: Gradfind to Adzuna (which returns 410 Gone)
    if items:
        gf0 = items[0]
        html_adzuna = "\n".join(gf0.get("job_page", {}).get("apply_markup", []))
        job_url0 = gf0["job_url"]
        jid0 = gf0["job_id"]
    else:
        jid0 = "38629"
        job_url0 = f"https://gradfind.co.uk/jobs/{jid0}"
        html_adzuna = (
            f'<a href="https://www.adzuna.co.uk/jobs/details/5992815822?utm_medium=api&amp;utm_source=00000000" '
            f'data-anon-apply="{jid0}" class="btn-primary">Apply on Adzuna</a>'
        )

    sess0 = FakeSession({
        job_url0: FakeResponse(job_url0, 200, html_adzuna),
        "https://www.adzuna.co.uk/jobs/details/5992815822": FakeResponse(
            "https://www.adzuna.co.uk/jobs/details/5992815822?utm_medium=api&utm_source=00000000", 410, "Gone"
        ),
    })
    job0 = {
        "site": "gradfind",
        "job_id": jid0,
        "job_url": job_url0,
        "apply_url": "_unknown_",
        "raw": {},
        "desc": "",
    }
    fin0, plat0, how0, err0 = resolve_portals.resolve(job0, sess0)
    assert plat0 == resolve_portals.GONE
    assert err0 == "HTTP 410"


def test_adzuna_410_gone():
    """Adzuna 410 response marks job as 'Gone (page removed)'."""
    url = "https://www.adzuna.co.uk/jobs/details/5953167660?utm_medium=api&utm_source=00000000"
    sess = FakeSession({url: FakeResponse(url, 410, "Page removed")})
    job = {
        "site": "adzuna",
        "job_id": "5953167660",
        "job_url": url,
        "apply_url": url,
        "raw": {},
        "desc": "",
    }
    fin, plat, how, err = resolve_portals.resolve(job, sess)
    assert plat == resolve_portals.GONE
    assert err == "HTTP 410"


def test_charityjob_and_jobsgopublic_need_browser():
    """Charityjob and Jobsgopublic with apply control having no link mark as needing browser."""
    cj_url = "https://www.charityjob.co.uk/jobs/katherine-low-settlement/elders-core-services-manager/1085271"
    cj_html = '<button id="ApplyButton" class="btn-apply trigger-application-details" job-id="1085271">How to apply</button>'
    sess_cj = FakeSession({cj_url: FakeResponse(cj_url, 200, cj_html)})
    job_cj = {
        "site": "charityjob",
        "job_id": "charityjob:1085271",
        "job_url": cj_url,
        "apply_url": "_unknown_",
        "raw": {},
        "desc": "",
    }
    fin, plat, how, err = resolve_portals.resolve(job_cj, sess_cj)
    assert plat == resolve_portals.NEEDS_BROWSER
    assert "needs browser" in how

    jgp_url = "https://www.jobsgopublic.com/job/probation-officer-49366"
    jgp_html = '<a target="_blank" rel="nofollow">Apply</a>'
    sess_jgp = FakeSession({jgp_url: FakeResponse(jgp_url, 200, jgp_html)})
    job_jgp = {
        "site": "jobsgopublic",
        "job_id": "49366",
        "job_url": jgp_url,
        "apply_url": "_unknown_",
        "raw": {},
        "desc": "",
    }
    fin, plat, how, err = resolve_portals.resolve(job_jgp, sess_jgp)
    assert plat == resolve_portals.NEEDS_BROWSER
    assert "needs browser" in how


def test_email_application_only():
    """Jobs with email applications only return platform 'Email application' and final_url 'mailto:...'."""
    job = {
        "site": "charityjob",
        "job_id": "charityjob:email-test",
        "job_url": "https://www.charityjob.co.uk/jobs/12345",
        "apply_url": "",
        "raw": {},
        "desc": "To apply, please email your CV and cover letter to recruitment@community-charity.org by Friday.",
    }
    fin, plat, how, err = resolve_portals.resolve(job)
    assert fin == "mailto:recruitment@community-charity.org"
    assert plat == "Email application"
    assert "email application" in how
    assert err == ""


def test_reject_guide_and_navigation_links():
    """Navigation, guide pages, advice articles, and job search links are never treated as application links."""
    assert resolve_portals.is_guide_or_nav("/guides/how-to-avoid-ghost-jobs", "How to Avoid Ghost Jobs When Applying") is True
    assert resolve_portals.is_guide_or_nav("/guides/how-to-apply-early", "How to Apply Early for More Graduate Interviews") is True
    assert resolve_portals.is_guide_or_nav("/career-advice/interview-tips", "Interview Tips & Advice") is True
    assert resolve_portals.is_guide_or_nav("https://www.gov.uk/guidance/vetting", "vetting charter") is True
    assert resolve_portals.is_guide_or_nav("https://careers.company.com/jobs/apply/123", "Apply for this role") is False
