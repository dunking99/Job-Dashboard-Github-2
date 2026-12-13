"""
=====================================================================
PIECE 1.2  -  CHAPTER 1: FINDING
REQUIREMENT: Decide which jobs from different sources are the same real-world job, and group them ("the same job on several sources becomes one").
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python find_duplicates.py --demo     |     python find_duplicates.py --selftest
Depends on: 1.1 (normalise.py). If normalise.py is missing, a tiny fallback copy below is used and a note is printed.
=====================================================================
"""

import re
import sys
import time
import hashlib
from difflib import SequenceMatcher
from urllib.parse import urlparse, parse_qsl, urlencode

UNKNOWN = "_unknown_"

# ---------------------------------------------------------------
# Import the normalising functions from piece 1.1. If that file is
# not next to this one, use the tiny fallback copies below so that
# --demo and --selftest still run on their own.
# ---------------------------------------------------------------
try:
    from normalise import norm_company, norm_title, split_locations, norm_place, primary_place
    HAVE_11 = True
except ImportError:
    HAVE_11 = False
    print("NOTE: normalise.py not found next to this file; using the tiny built-in fallback copy of its functions.")

    def norm_company(text):
        if not text or text == UNKNOWN:
            return ""
        text = re.sub(r"[^\w\s-]", " ", str(text).lower().replace("&", " and "))
        endings = {"ltd", "limited", "plc", "llp", "llc", "inc", "incorporated",
                   "corp", "corporation", "co", "uk", "group", "holdings"}
        return " ".join(w for w in text.split() if w not in endings)

    def norm_title(text):
        if not text or text == UNKNOWN:
            return ""
        text = str(text).lower()
        text = re.sub(r"\([^)]*\)", " ", text)
        text = re.sub(r"\[[^\]]*\]", " ", text)
        text = re.sub(r"[^\w\s-]", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    def split_locations(text):
        if not text or text == UNKNOWN:
            return []
        return [p.strip() for p in re.split(r"[;|]", str(text)) if p.strip()]

    def norm_place(text):
        if not text or text == UNKNOWN:
            return ""
        text = re.sub(r"[^\w\s]", " ", str(text).lower())
        return re.sub(r"\s+", " ", text).strip()

    def primary_place(text):
        p = split_locations(text)
        return norm_place(p[0]) if p else ""

# Links on these hosts are search-result / redirect pages, NOT employer
# apply pages. They must never be used ALONE to decide two jobs are the same.
REDIRECT_HOSTS = ("adzuna.co.uk", "jooble.org", "reed.co.uk", "totaljobs.co.uk",
                  "indeed.", "glassdoor.", "linkedin.", "ziprecruiter.", "monster.")

# Query parameters that are just tracking noise when comparing links.
TRACK_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term",
                "utm_content", "source", "ref", "gh_src", "lever-source",
                "se", "adref"}


def is_redirect_link(url):
    """True if the URL is on a known search/redirect domain list."""
    if not url or url == UNKNOWN:
        return False
    host = urlparse(str(url)).netloc.lower()
    return any(h in host for h in REDIRECT_HOSTS)


def apply_key(url):
    """A comparable key for an apply link: scheme, www., tracking params,
    fragment and trailing slashes removed."""
    if not url or url == UNKNOWN:
        return ""
    u = str(url).strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = u.split("#")[0]
    if "?" in u:
        base, _, q = u.partition("?")
        keep = [(k, v) for k, v in parse_qsl(q, keep_blank_values=True)
                if k not in TRACK_PARAMS]
        u = base + ("?" + urlencode(sorted(keep)) if keep else "")
    return u.rstrip("/")


class Group:
    """One real-world job: the member jobs (one per source) that are the same."""

    def __init__(self, members, reasons, confidence):
        self.members = members        # list of job dicts
        self.reasons = reasons        # list of strings, why they were grouped
        self.confidence = confidence  # "high" (rules 1-2) or "medium" (rule 3)

    def __repr__(self):
        ids = ", ".join(f"{m.get('source')}:{m.get('job_id')}" for m in self.members)
        return f"Group([{ids}], confidence={self.confidence}, reasons={self.reasons})"


def _prep(job):
    """Pre-compute the normalised values we compare, once per job."""
    loc = job.get("location") or ""
    places = {norm_place(p) for p in split_locations(loc)}
    places.discard("")
    au = job.get("apply_url") or ""
    return {
        "nc": norm_company(job.get("company")),
        "nt": norm_title(job.get("title")),
        "places": places,
        "pp": primary_place(loc),
        "ak": "" if is_redirect_link(au) else apply_key(au),
        "digits": set(re.findall(r"\d+", norm_title(job.get("title")))),
    }


def find_groups(jobs, near_out=None):
    """Return a list of Group.

    PERFORMANCE: we never compare every pair (that would be O(n^2) and far
    too slow for tens of thousands of jobs). Instead we first bucket jobs by
    apply-link key and by normalised company, and only compare jobs inside
    the same bucket. If buckets have size b, the work is O(sum of b^2),
    which for real data (buckets are small) is close to O(n).

    Matching rules, first match wins:
      1. same apply link (after cleaning, and not a redirect page)
      2. same company + same title + overlapping place (or both no place)
      3. same company + same primary place + title >= 0.92 similar

    NEVER group when: company normalises to empty; primary places are both
    known, different, and share no place; titles contain different numbers
    (Analyst 1 vs Analyst 2, 2026 vs 2027) -> those go to near_out instead.

    Three-way matches (A=B, B=C) end up in one group because we use
    union-find (connected components).
    """
    n = len(jobs)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    pair_reasons = []  # (i, j, reason, confidence)

    def union(i, j, reason, conf):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri
        pair_reasons.append((i, j, reason, conf))

    prepped = [_prep(j) for j in jobs]

    # Rule 1: same apply link
    by_apply = {}
    for i, p in enumerate(prepped):
        if p["ak"]:
            by_apply.setdefault(p["ak"], []).append(i)
    for bucket in by_apply.values():
        for other in bucket[1:]:
            union(bucket[0], other, "same apply link", "high")

    # Rules 2 and 3: only inside the same company bucket
    by_company = {}
    for i, p in enumerate(prepped):
        if p["nc"]:
            by_company.setdefault(p["nc"], []).append(i)

    for bucket in by_company.values():
        for a in range(len(bucket)):
            for b in range(a + 1, len(bucket)):
                i, j = bucket[a], bucket[b]
                pi, pj = prepped[i], prepped[j]
                if find(i) == find(j):
                    continue  # already in the same group
                # NEVER group: both primary places known, different, no shared place
                if pi["pp"] and pj["pp"] and pi["pp"] != pj["pp"] \
                        and not (pi["places"] & pj["places"]):
                    continue
                # NEVER group: different numbers in the titles (levels / years)
                if pi["digits"] and pj["digits"] and pi["digits"] != pj["digits"]:
                    if near_out is not None:
                        near_out.append((jobs[i], jobs[j],
                                         "near but different: different numbers in title"))
                    continue
                # Rule 2: exact same normalised title + place overlap (or both no place)
                if pi["nt"] and pi["nt"] == pj["nt"] and \
                        (pi["places"] & pj["places"] or (not pi["places"] and not pj["places"])):
                    union(i, j, "same company, title and place", "high")
                    continue
                # Rule 3: very similar title + same primary place
                if pi["nt"] and pj["nt"] and pi["pp"] == pj["pp"]:
                    ratio = SequenceMatcher(None, pi["nt"], pj["nt"]).ratio()
                    if ratio >= 0.92:
                        union(i, j, f"same company and place, title {ratio:.2f} similar", "medium")

    # Collect groups from the union-find roots (this merges three-way matches)
    by_root = {}
    for i in range(n):
        by_root.setdefault(find(i), []).append(i)
    reasons_by_root = {}
    conf_by_root = {}
    for (i, j, reason, conf) in pair_reasons:
        r = find(i)
        reasons_by_root.setdefault(r, [])
        if reason not in reasons_by_root[r]:
            reasons_by_root[r].append(reason)
        if conf == "medium":
            conf_by_root[r] = "medium"

    groups = []
    for r, members in by_root.items():
        groups.append(Group([jobs[i] for i in members],
                            reasons_by_root.get(r, []),
                            conf_by_root.get(r, "high")))
    return groups


def best_member(group):
    """The best copy of the job: longest description wins; tie -> newest posted_date."""
    return max(group.members,
               key=lambda m: (len(m.get("description") or ""), m.get("posted_date") or ""))


def group_id(group):
    """Stable id for a group: sha1 of the sorted normalised
    company + title + primary place of the group's best member."""
    best = best_member(group)
    parts = sorted([norm_company(best.get("company")),
                    norm_title(best.get("title")),
                    primary_place(best.get("location"))])
    return hashlib.sha1(" | ".join(parts).encode("utf-8")).hexdigest()


def _job(source, job_id, title, company, location, apply_url="",
         description="some description", posted_date="2026-01-01"):
    return {"source": source, "job_id": job_id, "title": title, "company": company,
            "location": location, "description": description, "apply_url": apply_url,
            "job_url": apply_url, "posted_date": posted_date}


def demo():
    """12 fake jobs: every rule fires at least once, plus 3 near-but-different cases."""
    print("=== PIECE 1.2 DEMO (find_duplicates.py) ===")
    if not HAVE_11:
        print("(running on the fallback copy of piece 1.1's functions)")
    jobs = [
        # rule 1 + rule 2: the same Barclays job on three sources
        _job("ats", "g1", "Graduate Analyst", "Barclays Bank PLC", "London, United Kingdom",
             apply_url="https://apply.barclays.com/grad/123?gh_src=ats", description="x" * 900),
        _job("reed", "r1", "Graduate Analyst (m/f/d) - London", "Barclays", "London",
             apply_url="https://apply.barclays.com/grad/123?utm_source=reed"),
        _job("adzuna", "a1", "Graduate Analyst - London", "Barclays", "London, UK",
             apply_url="https://www.adzuna.co.uk/jobs/land/abc", description="snippet"),
        # near but different: different numbers in the title
        _job("ats", "g2", "Analyst 1", "Acme Corp", "Manchester"),
        _job("reed", "r2", "Analyst 2", "Acme Corp Ltd", "Manchester, UK"),
        # near but different: different programme years
        _job("ats", "g3", "Graduate Programme 2026", "BigBank", "London"),
        _job("reed", "r3", "Graduate Programme 2027", "BigBank Group", "London, United Kingdom"),
        # rule 3: typo-level similar titles, same company and place
        _job("ats", "g4", "Software Engineer", "TechCo", "Edinburgh"),
        _job("reed", "r4", "Software Enginee", "TechCo Ltd", "Edinburgh, Scotland"),
        # same company + title but different cities: must NOT group
        _job("ats", "g5", "Analyst - London", "CityBank", "London"),
        _job("reed", "r5", "Analyst - Manchester", "CityBank PLC", "Manchester"),
        # unknown company: never grouped by rules 2-3
        _job("jooble", "j1", "Analyst", "_unknown_", "London"),
    ]
    near = []
    groups = find_groups(jobs, near_out=near)
    print(f"{len(jobs)} jobs -> {len(groups)} groups")
    for g in groups:
        print(" ", g)
    print("near but different (NOT grouped):")
    for (a, b, why) in near:
        print(f"   {a['source']}:{a['job_id']} vs {b['source']}:{b['job_id']} - {why}")


def selftest():
    """At least 10 asserts: each rule, each never-group case, three-way, speed."""
    # rule 1: same apply link after removing tracking params
    a = _job("ats", "1", "Analyst", "Acme", "London", apply_url="https://x.com/a?utm_source=reed")
    b = _job("reed", "2", "Analyst", "Acme", "London", apply_url="https://x.com/a?utm_source=adzuna&ref=z")
    g = find_groups([a, b])
    assert len(g) == 1 and "same apply link" in g[0].reasons and g[0].confidence == "high"

    # rule 2: same company (different legal endings), same title, same place
    c = _job("ats", "3", "Graduate Analyst (m/f/d) - London", "Barclays Bank PLC", "London, United Kingdom")
    d = _job("reed", "4", "Graduate Analyst - London", "Barclays", "London")
    g = find_groups([c, d])
    assert len(g) == 1 and "same company, title and place" in g[0].reasons

    # rule 3: similar title, medium confidence
    e = _job("ats", "5", "Software Engineer", "TechCo", "Edinburgh")
    f = _job("reed", "6", "Software Enginee", "TechCo Ltd", "Edinburgh")
    g = find_groups([e, f])
    assert len(g) == 1 and g[0].confidence == "medium" and any("similar" in r for r in g[0].reasons)

    # three-way match ends up as ONE group (union-find)
    g = find_groups([_job("ats", "x", "Analyst", "Acme", "London"),
                     _job("reed", "y", "Analyst", "Acme Ltd", "London, UK"),
                     _job("adzuna", "z", "Analyst", "Acme", "London")])
    assert len(g) == 1 and len(g[0].members) == 3

    # same company + title but different cities: NOT grouped
    g = find_groups([_job("ats", "p", "Analyst - London", "CityBank", "London"),
                     _job("reed", "q", "Analyst - Manchester", "CityBank", "Manchester")])
    assert len(g) == 2

    # different numbers in titles: NOT grouped, reported as near-but-different
    near = []
    g = find_groups([_job("ats", "n1", "Analyst 1", "Acme", "Manchester"),
                     _job("reed", "n2", "Analyst 2", "Acme", "Manchester")], near_out=near)
    assert len(g) == 2 and len(near) == 1

    # programme years 2026 vs 2027: near but different
    near = []
    g = find_groups([_job("ats", "y1", "Graduate Programme 2026", "BigBank", "London"),
                     _job("reed", "y2", "Graduate Programme 2027", "BigBank", "London")], near_out=near)
    assert len(g) == 2 and len(near) == 1

    # unknown company is never grouped by rules 2-3
    g = find_groups([_job("jooble", "u1", "Analyst", "_unknown_", "London"),
                     _job("reed", "u2", "Analyst", "_unknown_", "London")])
    assert len(g) == 2

    # redirect-domain apply links are NOT used alone to group
    g = find_groups([_job("adzuna", "ra", "Analyst", "Acme", "London",
                          apply_url="https://www.adzuna.co.uk/jobs/land/abc"),
                     _job("adzuna", "rb", "Analyst", "Other Co", "London",
                          apply_url="https://www.adzuna.co.uk/jobs/land/abc")])
    assert len(g) == 2

    # group_id is stable for the same group
    pair = [_job("ats", "s1", "Analyst", "Acme", "London"), _job("reed", "s2", "Analyst", "Acme", "London")]
    assert group_id(find_groups(pair)[0]) == group_id(find_groups(pair)[0])

    # best member = longest description
    grp = find_groups([_job("ats", "b1", "Analyst", "Acme", "London", description="short"),
                       _job("reed", "b2", "Analyst", "Acme", "London", description="much longer description")])
    assert best_member(grp[0])["job_id"] == "b2"

    # SPEED CHECK: 20,000 fake jobs must group in under 10 seconds
    many = [_job(f"s{i % 10}", f"id{i}", f"Role {i % 50}", f"Company {i % 4000}",
                 "London, United Kingdom" if i % 2 else "Manchester") for i in range(20000)]
    t0 = time.perf_counter()
    groups = find_groups(many)
    dt = time.perf_counter() - t0
    assert dt < 10, f"too slow: {dt:.1f}s"
    assert 0 < len(groups) < 20000
    print(f"SELFTEST PASSED (20,000 jobs grouped in {dt:.2f}s)")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print("Run with:  python find_duplicates.py --demo   or   python find_duplicates.py --selftest")
