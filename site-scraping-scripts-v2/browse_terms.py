"""Term counting for browse.py: key terms (fixed list) and learned terms (most common words/phrases in the titles)."""
import re
from collections import Counter
from itertools import combinations
from functools import lru_cache

from key_terms import ALLOW_SHORT, FOLD, KEY_TERMS, PREFIX_FOLD, STOP

KEY_RE = [(label, re.compile(rx)) for label, rx in KEY_TERMS]
WORD = re.compile(r"[^\W\d_]+")  # letters only (unicode)

_state = {"plural": {}, "noise": frozenset()}


def tokens(text):
    return WORD.findall((text or "").lower())


def setup(titles, locations, min_place=100):
    """Learn from the whole table: which plurals fold into singulars, and which words are place names."""
    cnt = Counter(w for t in titles for w in tokens(t))
    plural = {w: w[:-1] for w in cnt if w.endswith("s") and len(w) > 4 and cnt.get(w[:-1], 0) > cnt[w]}
    place = Counter(w for loc in locations for w in set(tokens(loc)))
    _state["plural"] = plural
    _state["noise"] = frozenset(w for w, c in place.items() if c >= min_place)
    terms.cache_clear()


def fold(w):
    if w in FOLD:
        return FOLD[w]
    for p, to in PREFIX_FOLD:
        if w.startswith(p):
            return to
    return _state["plural"].get(w, w)


def keep(w):
    return w not in STOP and w not in _state["noise"] and (len(w) >= 3 or w in ALLOW_SHORT)


@lru_cache(maxsize=300000)
def terms(title):
    """Learned terms for one title: single words and 2-word phrases, folded, each once."""
    out, prev = set(), None
    for w in tokens(title):
        if not keep(w):
            prev = None
            continue
        w = fold(w)
        out.add(w)
        if prev and prev != w:
            out.add(prev + " " + w)
        prev = w
    return frozenset(out)


def key_hits(title):
    t = (title or "").lower()
    return [label for label, rx in KEY_RE if rx.search(t)]


def key_match(title, label):
    t = (title or "").lower()
    return any(rx.search(t) for l, rx in KEY_RE if l == label)


def learned_match(title, term):
    return term in terms(title)


@lru_cache(maxsize=2000)
def _word_re(term):
    return re.compile(r"\b" + re.escape(term.lower()) + r"\b")


def any_match(title, term):
    """For the exclude box: a key term, a learned term, or any typed word/phrase (whole words)."""
    return key_match(title, term) or learned_match(title, term.lower()) or bool(_word_re(term).search((title or "").lower()))


def count_titles(titles, top=30, min_count=2):
    """-> (learned [(term, jobs)], key [(label, jobs)]) for a list of titles."""
    learned, key, pairs = Counter(), Counter(), Counter()
    for t in titles:
        learned.update(terms(t))
        hits = key_hits(t)
        key.update(hits)
        pairs.update(combinations(hits, 2))  # hits are in KEY_TERMS order, so (a, b) is one fixed pair
    return ([(w, c) for w, c in learned.most_common(top * 3) if c >= min_count][:top],
            [(label, key.get(label, 0)) for label, _ in KEY_TERMS],
            [(f"{a} + {b}", c) for (a, b), c in pairs.most_common(40)])
