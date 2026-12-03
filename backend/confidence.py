"""Final answer confidence (gate 0.8).

confidence = 0.35*self + 0.35*groundedness + 0.2*retrieval + 0.1*intent  - penalties
groundedness = 0.5*valid-citation fraction + 0.5*sentence support, where a sentence is
"supported" when ≥50% of its content words occur in the retrieved policy + order + guardrail
facts (a cheap, NLI-free faithfulness check).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .rag import tokenize

SENT = re.compile(r"(?<=[.!?])\s+|\n+")
CITE = re.compile(r"\[([A-Z]{2,5}-\d{1,2}\.\d{1,2})\]")   # only explicit [ID] citations count
# words that are fine without grounding (tone / glue)
FREE = set("""sorry apologise apologize understand frustrating help happy thanks thank glad assist
ship assistant shopzilla ai let know anything else today right away sure course certainly
check checked look looking update connect team agent""".split())


@dataclass
class Score:
    value: float
    self_conf: float
    groundedness: float
    retrieval: float
    intent: float
    penalties: list[str]

    def detail(self) -> str:
        p = f" penalties={','.join(self.penalties)}" if self.penalties else ""
        return (f"{self.value:.2f} = .35*self {self.self_conf:.2f} + .35*grounded {self.groundedness:.2f} "
                f"+ .2*retrieval {self.retrieval:.2f} + .1*intent {self.intent:.2f}{p}")


def score(reply: str, cited: list[str], *, retrieved_ids: set[str], context_text: str,
          self_conf: float, retrieval: float, intent_conf: float, violations: list[str]) -> Score:
    cited = list(dict.fromkeys(cited + CITE.findall(reply)))
    penalties: list[str] = []
    valid = [c for c in cited if c in retrieved_ids]
    cite_frac = (len(valid) / len(cited)) if cited else 0.0
    if not cited:
        penalties.append("uncited")
    if len(valid) < len(cited):
        penalties.append("invalid_citation")
    vocab = set(tokenize(context_text))
    sents = [s for s in SENT.split(reply) if len(tokenize(s)) >= 3]
    supported = 0
    for s in sents:
        toks = [t for t in tokenize(CITE.sub("", s)) if t not in FREE]
        if not toks or sum(t in vocab for t in toks) / len(toks) >= 0.5:
            supported += 1
    support = supported / len(sents) if sents else 0.0
    grounded = 0.5 * cite_frac + 0.5 * support
    val = 0.35 * self_conf + 0.35 * grounded + 0.2 * retrieval + 0.1 * intent_conf
    if not cited:
        val -= 0.1
    if violations:
        penalties.append("guardrail_violation")
        val -= 0.15
    return Score(round(max(0.0, min(1.0, val)), 3), self_conf, round(grounded, 3), round(retrieval, 3),
                 round(intent_conf, 3), penalties)
