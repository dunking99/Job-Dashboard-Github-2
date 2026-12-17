"""Small text helpers shared by the CV lab: words, numbers, filler words, skill vocabulary."""
import html
import re

STOP = set("""a an and are as at be been but by can for from has have in into is it its of on or our that the their this to was were will
with we you your they them who what when which while also about across all any more most other over such than then there these those
through under up very within without work working role team teams use using used new each per via based i my me am if not no so do does""".split())
# words that appear in nearly every advert and say nothing about what the job is
FILLER = set("""build building built including include includes year years graduate graduates level first second third opportunity opportunities
programme program programmes scheme schemes candidate candidates looking ability able strong excellent good great skills skill experience
experienced company business support ensure ensuring develop developing development within join joining career careers apply application
applications position positions vacancy successful successfully key help helping provide providing responsible responsibilities
requirements required essential desirable knowledge understanding opportunity people someone person part full time permanent contract
based location london uk united kingdom salary competitive benefits package offer offers working environment organisation organization
client clients customer customers service services manage managing management project projects process processes ideal passion passionate
motivated enthusiastic communication communicate communicates team player deliver delivering delivery different various range wide
make making take taking get getting need needs want works great new future current day days week weeks month months one two three
junior entry trainee intern internship placement summer industrial analyst assistant officer associate executive coordinator""".split())
SKILLS = set("""python sql excel vba r stata spss tableau powerbi power bi pandas numpy matlab java javascript typescript node nodejs react c++ c# html css
git docker aws azure gcp bloomberg refinitiv factset sas scala rust go golang julia latex nvivo qualtrics jira confluence sharepoint
tensorflow pytorch sklearn scikit llm llms nlp rag api apis excel powerpoint word access salesforce sap oracle workday""".split())
NUM_RX = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|k\b|m\b|bn\b|million|billion|thousand)?", re.I)


def words(text):
    out = set()
    for w in re.findall(r"[a-z][a-z0-9+#]{1,}", (text or "").lower()):
        if w in STOP:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def content_words(text):
    return {w for w in words(text) if w not in FILLER and len(w) > 2}


def numbers(text):
    """The numbers a text asserts, as normalised strings: '74', '12', '31%', '2,600' -> '2600'."""
    out = []
    for m in NUM_RX.finditer(text or ""):
        n = m.group(1).replace(",", "")
        n = n.rstrip(".")
        out.append(n + (m.group(2) or "").lower().replace("million", "m").replace("billion", "bn").replace("thousand", "k"))
    return sorted(set(out))


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def to_text(s):
    """HTML, escaped HTML or plain text -> plain text with line breaks kept."""
    s = s or ""
    if s.strip() in ("", "_unknown_"):
        return ""
    if "&lt;" in s and "<" not in s:
        s = html.unescape(s)
    if re.search(r"<[a-zA-Z/][^>]*>", s):
        s = re.sub(r"(?is)<(script|style|noscript|nav|header|footer|form|svg).*?</\1>", " ", s)
        s = re.sub(r"(?is)<!--.*?-->", " ", s)
        s = re.sub(r"(?i)<br\s*/?>", "\n", s)
        s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
        s = re.sub(r"(?i)</(p|div|li|h\d|ul|ol|tr|section|article)>", "\n", s)
        s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()
