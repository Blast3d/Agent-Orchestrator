"""Deterministic local shortlist of related notes for an approved note collection.

Pairs are scored by IDF-weighted cosine over words, snake/camel identifier parts, adjacent-word
phrases and whole identifiers. Candidates come only from postings of uncommon features, so work
follows shared rare terms rather than all pairs. Stdlib only, no I/O, no mutable module state.
"""
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from itertools import islice

MAX_CHARS, MAX_TOKENS = 8000, 400  # per field; bounds long or repetitive text
MIN_SCORE, CROSS_MIN_SCORE = 0.15, 0.2  # cross-project bar is higher and needs grounding
DUPLICATE_SCORE = 0.8  # at or above: kind 'duplicate'
SINGLE_PENALTY = 0.5  # one shared word and no shared phrase is weak evidence
TITLE_BOOST, PHRASE_BOOST = 1.5, 0.5  # phrases gain 0.5 per extra word, at most two

STOPWORDS = frozenset("""
a about across after all also an and any are as at be been before both but by can could do does each
for from has have how if in into is it its may more must not of on only or our over per should so than
that the their then there these this those to under via was we were when which while will with within
you your add added update updated change changed fix fixed make use used using check verify verified
ensure new now work works run note notes file code data accepted approved review reviewed reviews evidence
""".split())
GENERIC_TAGS = frozenset("note notes misc general todo review reviewed accepted docs bug fix feature wip".split())
BOILERPLATE = re.compile(r"(?i)\b(?:accepted review|review evidence|task)\s*:")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
PART = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+[0-9]*|[0-9]+")  # camelCase / snake_case pieces


def _rare_features(text: str) -> set[str]:
    """Words, adjacent-word phrases and whole snake/camel identifiers of one field."""
    feats: set[str] = set()
    stream: list[str] = []
    for match in islice(WORD.finditer(BOILERPLATE.sub(" ", text[:MAX_CHARS])), MAX_TOKENS):
        parts = [p.lower() for p in PART.findall(match.group()[:64])]
        if len(parts) > 1:  # quota_admission_check and quotaAdmissionCheck share this
            feats.add(" ".join(parts))
        stream += [p for p in parts if len(p) > 1 and not p.isdigit() and p not in STOPWORDS]
    feats.update(stream)
    feats.update(f"{a} {b}" for a, b in zip(stream, stream[1:]) if a != b)
    return feats


def _signals(terms: list[tuple[float, str]]) -> list[str]:
    """Up to four shared terms by contribution, skipping words inside a chosen phrase."""
    chosen: list[str] = []
    for _, term in sorted(terms, key=lambda t: (-t[0], t[1])):
        if not any(set(term.split()) <= set(c.split()) for c in chosen):
            chosen.append(term)
            if len(chosen) == 4:
                break
    return chosen


def rare_pairs(records: Iterable[dict], *, limit: int = 4) -> Iterator[dict]:
    """Yield up to `limit` {source_id, target_id, score, signals, kind} dicts per source,
    sources in input order, targets by score then id. Bad limit/duplicate ids: ValueError."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a non-negative int")
    records = list(records)
    ids = [r["id"] for r in records]
    if len(set(ids)) != len(ids):
        raise ValueError("record ids must be unique")
    return _generate(records, limit)


def _generate(records: list[dict], limit: int) -> Iterator[dict]:
    if limit == 0 or len(records) < 2:
        return
    titles, feats = [], []
    for r in records:
        titles.append(_rare_features(str(r.get("title") or "")))
        fs = titles[-1] | _rare_features(str(r.get("content") or ""))
        for tag in islice(r.get("tags") or (), 16):
            if str(tag).strip().lower() not in GENERIC_TAGS:
                fs |= _rare_features(str(tag))
        feats.append(fs)
    n, df = len(records), Counter(f for fs in feats for f in fs)
    cap = max(3, math.isqrt(n))  # features in more records than this are too common to use
    weights, postings = [], defaultdict(list)
    for i, fs in enumerate(feats):
        weights.append({})
        for f in sorted(fs):  # sorted keys keep float sums independent of input order
            if df[f] <= cap:
                boost = (1 + PHRASE_BOOST * min(2, f.count(" "))) * (TITLE_BOOST if f in titles[i] else 1)
                weights[i][f] = math.log(1 + n / df[f]) * boost
                if df[f] > 1:
                    postings[f].append(i)
    norms = [math.sqrt(sum(v * v for v in w.values())) or 1.0 for w in weights]
    for i, src in enumerate(records):
        shared = defaultdict(list)  # target index -> [(contribution, feature)]
        for f, wf in weights[i].items():
            for j in postings.get(f, ()):
                if j != i:
                    shared[j].append((wf * weights[j][f], f))
        ranked = []
        for j, terms in shared.items():
            grounded = len(terms) > 1 or " " in terms[0][1]  # a shared phrase or several terms
            score = min(1.0, sum(c for c, _ in terms) / (norms[i] * norms[j]))
            score *= 1.0 if grounded else SINGLE_PENALTY
            cross = src.get("project_id") != records[j].get("project_id")
            if (grounded or not cross) and score >= (CROSS_MIN_SCORE if cross else MIN_SCORE):
                ranked.append((round(score, 4), repr(records[j]["id"]), j))
        ranked.sort(key=lambda t: (-t[0], t[1]))
        for score, _, j in ranked[:limit]:
            yield {"source_id": src["id"], "target_id": records[j]["id"], "score": score,
                   "signals": _signals(shared[j]),
                   "kind": "duplicate" if score >= DUPLICATE_SCORE else "candidate"}
