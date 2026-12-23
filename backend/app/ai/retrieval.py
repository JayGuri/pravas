"""Lexical retrieval over the knowledge base: BM25F (title + body) with synonym/Hinglish expansion,
an intent boost and a country boost.

Why lexical and not embeddings: the KB is ~350 short, entity-dense chunks (university names, course
titles, fee figures). BM25 handles exact names and numbers well, needs no model download or GPU, starts
in milliseconds and is fully explainable. Quality is measured in evals/retrieval_eval.py.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from app.ai.kb import Chunk, custom_chunk, load_kb
from app.ai.nlu import INTENT_MARKERS, classify_intent

K1 = 1.2
FIELDS = {"title": (2.5, 0.5), "text": (1.0, 0.75)}  # field: (weight, b)

STOPWORDS = set(
    "a an the is are was were be been am i me my we our you your he she it its they them their this that these those "
    "of in on at to for from by with about as into than then so if or and but not no do does did doing done can could "
    "would should will shall may might must have has had having what which who whom whose when where why how there "
    "here any some all each more most much many very just also only please tell know want need like get give "
    "hai hain ka ki ke ko se mein me kya kaise kab aur bhi toh na ho hoga mujhe main hum aap "
    "problem issue okay ok good better best possible allowed affect matter really buy find take go going help "
    "way thing things someone anyone yes still there's what's i'm while during after before since until within "
    "without between again ever every m s ll ve re".split()
)


# Phrase-level rewrites applied before tokenising (multi-word Hinglish / slang → KB vocabulary).
PHRASES = {
    "stay back": "graduate route post study work",
    "post study": "graduate route post study work",
    "part time": "part-time work hours",
    "cost of living": "living costs monthly",
    "living cost": "living costs monthly",
    "bank balance": "maintenance funds financial requirements",
    "visa fee": "visa costs application fee",
    "show money": "maintenance funds financial requirements",
    "kitna kharcha": "cost total",
    "kitne paise": "cost fees",
    "lakh": "budget cost total",
}

# Token-level expansions (added at half weight).
SYNONYMS: dict[str, list[str]] = {
    "kharcha": ["cost", "expenses"],
    "paisa": ["cost", "money"],
    "paise": ["cost", "money"],
    "kitna": ["cost"],
    "fees": ["tuition", "fee"],
    "fee": ["tuition"],
    "tuition": ["fee"],
    "expensive": ["cost"],
    "cheap": ["affordable", "cost"],
    "afford": ["cost", "budget"],
    "psw": ["graduate", "route", "post", "study", "work"],
    "job": ["work", "employment"],
    "jobs": ["work"],
    "naukri": ["job", "work"],
    "salary": ["work", "salaries"],
    "padhai": ["study"],
    "ielts": ["english", "language"],
    "pte": ["english", "language"],
    "toefl": ["english", "language"],
    "uni": ["university"],
    "unis": ["university"],
    "college": ["university"],
    "colleges": ["university"],
    "accommodation": ["housing", "halls"],
    "hostel": ["accommodation", "halls"],
    "rent": ["accommodation"],
    "flat": ["accommodation"],
    "loan": ["loans", "bank"],
    "loans": ["loan"],
    "dubai": ["uae"],
    "uae": ["dubai"],
    "england": ["uk"],
    "britain": ["uk"],
    "scotland": ["uk"],
    "ms": ["msc", "masters"],
    "masters": ["msc", "master"],
    "master": ["msc"],
    "mba": ["business"],
    "cs": ["computer", "science"],
    "ds": ["data", "science"],
    "ai": ["artificial", "intelligence"],
    "ml": ["machine", "learning"],
    "visa": ["student"],
    "refusal": ["rejection", "refused"],
    "sop": ["statement", "purpose"],
    "lor": ["recommendation", "letter"],
    "deadline": ["deadlines", "timeline"],
    "scholarship": ["scholarships", "funding"],
    "scholarships": ["scholarship", "funding"],
    "pr": ["settle", "skilled", "worker"],
    "documents": ["checklist", "document"],
    "intake": ["intakes", "september", "january"],
    "ranking": ["qs", "rank"],
    "rank": ["qs"],
    "wife": ["dependant", "family", "spouse"],
    "husband": ["dependant", "family", "spouse"],
    "spouse": ["dependant", "family"],
    "family": ["dependant"],
    "kids": ["dependant", "family", "children"],
    "lakh": ["budget", "inr"],
    "enough": ["budget"],
    "admission": ["admit", "accept", "offer", "application"],
    "admit": ["admission", "accept", "offer"],
    "groceries": ["grocery", "food"],
    "grocery": ["food"],
    "live": ["living"],
    "stay": ["accommodation", "living"],
}

_COUNTRY_TERMS = {
    "UK": {"uk", "london", "england", "britain", "scotland", "russell"},
    "Ireland": {"ireland", "dublin", "irish", "cork", "galway"},
    "UAE": {"uae", "dubai", "emirate"},
}

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")


def stem(tok: str) -> str:
    """Tiny suffix stripper: enough to match living/live, studies/study, required/require, fees/fee."""
    if tok.replace(".", "").isdigit() or len(tok) <= 3:
        return tok
    if tok.endswith("ies") and len(tok) > 4:
        tok = tok[:-3] + "y"
    elif tok.endswith("s") and not tok.endswith(("ss", "us", "is")):
        tok = tok[:-1]
    if tok.endswith("ing") and len(tok) > 5:
        tok = tok[:-3]
    elif tok.endswith("ed") and len(tok) > 4:
        tok = tok[:-2]
    if tok.endswith("e") and len(tok) > 4:  # long words only, so "care" never becomes "car"
        tok = tok[:-1]
    return tok


# Query words are stemmed before the lookup, so the keys must be too ("expensive" arrives as "expensiv").
_SYNONYMS_BY_STEM: dict[str, list[str]] = {}
for _word, _expansions in SYNONYMS.items():
    _SYNONYMS_BY_STEM.setdefault(stem(_word), []).extend(_expansions)


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


# Terms this common (in more than ~12% of chunks) say little about what a question is *about*.
GENERIC_DF = 0.12
MIN_COVERAGE = 0.5


@dataclass
class Hit:
    chunk: Chunk
    score: float
    coverage: float = 1.0  # share of the query's distinctive terms this chunk contains


@dataclass
class Query:
    terms: dict[str, float]  # stemmed term -> query weight (1.0 original, 0.5 synonym, 0.3 number)
    distinctive: dict[str, list[str]]  # original distinctive term -> itself + synonyms (any counts as covered)


class Index:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.tf: list[dict[str, Counter]] = []
        self.vocab: list[set[str]] = []
        self.lens: dict[str, list[int]] = {f: [] for f in FIELDS}
        df: Counter = Counter()
        for c in chunks:
            body = c.text[len(c.title) :] if c.text.startswith(c.title) else c.text
            per = {"title": Counter(tokenize(c.title)), "text": Counter(tokenize(body))}
            self.tf.append(per)
            self.vocab.append(set(per["title"]) | set(per["text"]))
            for f in FIELDS:
                self.lens[f].append(sum(per[f].values()))
            df.update(self.vocab[-1])
        n = max(len(chunks), 1)
        self.n = n
        self.df = df
        self.avg = {f: (sum(v) / n) or 1.0 for f, v in self.lens.items()}
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self.max_idf = max(self.idf.values(), default=1.0)

    def is_generic(self, term: str) -> bool:
        return self.df.get(term, 0) / self.n > GENERIC_DF

    def score(self, i: int, weighted_terms: dict[str, float]) -> float:
        total = 0.0
        for term, qw in weighted_terms.items():
            idf = self.idf.get(term)
            if idf is None:
                continue
            tf_sum = 0.0
            for f, (w, b) in FIELDS.items():
                tf = self.tf[i][f].get(term, 0)
                if tf:
                    tf_sum += w * tf / (1 - b + b * self.lens[f][i] / self.avg[f])
            if tf_sum:
                total += qw * idf * tf_sum / (K1 + tf_sum)
        return total

    def coverage(self, i: int, q: Query) -> float:
        if not q.distinctive:
            return 1.0
        total = covered = 0.0
        for term, variants in q.distinctive.items():
            weight = self.idf.get(term, self.max_idf)  # unknown words are maximally distinctive
            total += weight
            if any(v in self.vocab[i] for v in variants):
                covered += weight
        return covered / total


# Conversational words that still help ranking but say nothing about what is being asked, so they don't
# count towards coverage ("my family can arrange maybe 18 lakhs, is that enough?").
FILLER = {
    stem(w)
    for w in (
        "maybe arrange arranged enough compare comparing think planning family needed rupee rupees inr rs one total"
    ).split()
}


def parse_query(query: str, index: Index) -> Query:
    q = query.lower()
    for phrase, repl in PHRASES.items():
        if phrase in q:
            q = q + " " + repl
    terms: dict[str, float] = {}
    distinctive: dict[str, list[str]] = {}
    # When the message asks something, only the question sentences decide coverage; the rest is context
    # ("What is the IELTS requirement for Trinity? I scored 7").
    asked = " ".join(re.findall(r"[^.?!]*\?", query)) or query
    asked_tokens = tokenize(asked.lower())
    for t in tokenize(query.lower()) + [x for x in tokenize(q) if x not in tokenize(query.lower())]:
        is_number = t.replace(".", "").isdigit()
        terms[t] = max(terms.get(t, 0), 0.3 if is_number else 1.0)
        syns = [stem(s) for s in _SYNONYMS_BY_STEM.get(t, [])]
        for st in syns:
            terms[st] = max(terms.get(st, 0), 0.5)
        if not is_number and t not in FILLER and not index.is_generic(t) and t in asked_tokens:
            distinctive[t] = [t, *syns]
    return Query(terms, distinctive)


def expand_query(query: str) -> dict[str, float]:
    return parse_query(query, get_index()).terms


_index: Index | None = None
_custom: list[Chunk] = []


def get_index() -> Index:
    global _index
    if _index is None:
        _index = Index(load_kb().chunks + _custom)
    return _index


def set_custom_entries(entries: list[dict]) -> None:
    """Install counsellor-authored KB entries (kb_entries collection) and rebuild the index lazily."""
    global _index, _custom
    _custom = [custom_chunk(e) for e in entries]
    _index = None


def search(query: str, k: int = 5, intent: str | None = None, countries: list[str] | None = None) -> list[Hit]:
    index = get_index()
    q = parse_query(query, index)
    if not q.terms:
        return []
    markers = INTENT_MARKERS.get(intent or classify_intent(query)[0], ())
    mentioned = {c for c, words in _COUNTRY_TERMS.items() if set(q.terms) & words} or set(countries or [])
    question = "?" in query or bool(re.match(r"\s*(what|how|can|is|are|do|does|which|when|why|should)\b", query, re.I))

    hits: list[Hit] = []
    for i, chunk in enumerate(index.chunks):
        s = index.score(i, q.terms)
        if s <= 0:
            continue
        cov = index.coverage(i, q)
        s *= 0.4 + 0.6 * cov  # reward chunks that address the whole question
        if markers and any(m in chunk.id for m in markers):
            s *= 1.3
        if mentioned and chunk.country:
            s *= 1.25 if chunk.country in mentioned else 0.7
        if chunk.source_type == "custom":
            s *= 1.15  # counsellor-verified answers outrank generic material
        elif chunk.source_type == "faq" and question:
            s *= 1.2  # curated Q&A answers questions better than reference tables
        hits.append(Hit(chunk, round(s, 3), round(cov, 2)))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:k]


def _vocab(chunk: Chunk) -> set[str]:
    index = get_index()
    return index.vocab[index.chunks.index(chunk)]  # ponytail: linear lookup, fine for a few hundred chunks


def passages_for(hits: list[Hit], min_score: float) -> list[Hit]:
    """The passages handed to the model: the strong hits, at most three."""
    return [h for h in hits if h.score >= min_score * 0.75][:3]


def is_grounded(hits: list[Hit], min_score: float) -> bool:
    """Answerable when a strong passage covers most of what was asked. A passage near-tied with the first counts
    too: intent and country boosts can rank a narrower passage just above the one that answers the question.
    Short questions ("Is UCL good?") can't score high, so a passage covering every word passes at 80% of the bar."""
    if not hits:
        return False
    if hits[0].score < min_score:
        return hits[0].score >= 0.8 * min_score and hits[0].coverage == 1.0
    return any(h.score >= 0.85 * hits[0].score and h.coverage >= MIN_COVERAGE for h in hits[:3])


def most_relevant(passages: list[Hit], query: str) -> Hit:
    """The passage to quote on its own: the best IDF-weighted match, counting a word in the title twice.

    Rare words name the topic ("Manchester") where common ones ("cost", "year") don't, and a title match
    marks the passage that is *about* the question rather than one that merely mentions its words.
    Ties keep the higher-ranked passage.
    """
    words = set(tokenize(query))
    idf = get_index().idf

    def weight(terms: set[str]) -> float:
        return sum(idf.get(w, 0.0) for w in words & terms)

    return max(passages, key=lambda h: 2 * weight(set(tokenize(h.chunk.title))) + weight(_vocab(h.chunk)))


def best_lines(hit: Hit, query: str, max_chars: int) -> str:
    """The lines of a passage most relevant to the query, in their original order, as readable sentences."""
    body = hit.chunk.text
    if body.startswith(hit.chunk.title):
        body = body[len(hit.chunk.title) :]
    body = re.sub(r"^\s*Q:.*?\nA:\s*", "", body.strip(), flags=re.S)
    # Turn "Header:\n  child" outlines into self-contained lines ("Header: child").
    lines: list[str] = []
    header = ""
    for raw in body.splitlines():
        line = raw.strip(" -")
        if not line:
            continue
        if line.endswith(":"):
            header = line[:-1]
            continue
        indented = raw.startswith("  ")
        lines.append(f"{header}: {line}" if header and indented else line)
        if not indented:
            header = ""
    split = (s.strip() for line in lines for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line))
    sentences = list(dict.fromkeys(s for s in split if s))  # tables repeat cells; say each once
    if not sentences:
        return ""
    qterms = set(parse_query(query, get_index()).terms)
    scored = [(len(qterms & set(tokenize(s))), -i, s) for i, s in enumerate(sentences)]
    picked: list[tuple[int, str]] = []
    used = 0
    for overlap, neg_i, s in sorted(scored, reverse=True):
        if picked and (overlap == 0 or used + len(s) > max_chars):
            continue
        picked.append((-neg_i, s))
        used += len(s)
        if used >= max_chars:
            break
    text = " ".join(s if s.endswith((".", "!", "?")) else s + "." for _, s in sorted(picked))
    return text[: max_chars + 120]
