"""Intent classifier (TF-IDF word+char n-grams -> calibrated LogisticRegression) and complexity scorer."""
from __future__ import annotations

import hashlib
import json
import pickle
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from .config import CACHE_DIR, DATA_DIR
from .synth import generate
from .taxonomy import BY_LABEL, LABELS

TRAIN_PATH = DATA_DIR / "intent_train.json"
MODEL_PATH = CACHE_DIR / "intent_clf.pkl"


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.lower()).strip()


def build_pipeline() -> Pipeline:
    feats = FeatureUnion([
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True, min_df=1)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2)),
    ])
    base = LogisticRegression(C=20.0, max_iter=3000)
    clf = CalibratedClassifierCV(base, method="sigmoid", cv=3)
    return Pipeline([("feats", feats), ("clf", clf)])


def load_training() -> list[dict[str, str]]:
    if TRAIN_PATH.exists():
        return json.loads(TRAIN_PATH.read_text(encoding="utf-8"))
    rows = generate(per_label=40)
    TRAIN_PATH.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return rows


class IntentClassifier:
    def __init__(self) -> None:
        self.pipe: Pipeline | None = None

    def train(self, rows: list[dict[str, str]] | None = None, cache: bool = True) -> "IntentClassifier":
        rows = rows if rows is not None else load_training()
        import sklearn  # a pickle from another sklearn version must be retrained, not loaded
        digest = hashlib.sha1((json.dumps(rows, sort_keys=True) + sklearn.__version__).encode()).hexdigest()[:12]
        path = MODEL_PATH.with_name(f"intent_clf_{digest}.pkl")   # key in the name: stale pickles are never opened
        if cache and path.exists():
            try:
                blob = pickle.loads(path.read_bytes())
                if blob.get("digest") == digest:
                    self.pipe = blob["pipe"]
                    return self
            except Exception:  # noqa: BLE001 - stale / incompatible pickle -> retrain
                pass
        self.pipe = build_pipeline()
        self.pipe.fit([_norm(r["text"]) for r in rows], [r["label"] for r in rows])
        if cache:
            path.write_bytes(pickle.dumps({"digest": digest, "pipe": self.pipe}))
        return self

    def predict_proba(self, text: str) -> list[tuple[str, float]]:
        assert self.pipe is not None, "classifier not trained"
        probs = self.pipe.predict_proba([_norm(text)])[0]
        classes = self.pipe.classes_
        order = np.argsort(probs)[::-1]
        return [(str(classes[i]), float(probs[i])) for i in order[:5]]


# ------------------------------------------------------------------ complexity signals
LEX = {
    "anger": re.compile(r"\b(worst|pathetic|useless|horrible|terrible|disgusting|angry|furious|fed up|"
                        r"cheat(ed|ing|ers)?|scam(mers)?|fraud company|bakwas|ghatiya|bekar|nonsense|"
                        r"ridiculous|shame|hate|wtf|damn|bloody|idiots?|stupid|frustrat\w*|unacceptable)\b", re.I),
    "legal_threat": re.compile(r"(consumer (court|forum)|lawyer|advocate|legal (action|notice)|\bsue\b|"
                               r"\bpolice\b|\bfir\b|court case|cyber cell|legal complaint)", re.I),
    "fraud": re.compile(r"(hack(ed)?|unauthori[sz]ed|phishing|scam (call|message)|fake (call|sms|agent)|"
                        r"someone (else )?(placed|ordered|used|logged)|account takeover|stolen card|"
                        r"kisi ne mere account)", re.I),
    "human_request": re.compile(r"(talk|speak|connect|transfer)\w* (to|with) (a |an |the |your )?"
                                r"(human|agent|person|manager|supervisor|executive|real person|someone)|"
                                r"\b(human agent|real person|customer care executive|manager please|"
                                r"insaan se baat|call me back)\b", re.I),
    "safety": re.compile(r"\b(fire|smoke|smoking|caught fire|burn(ed|t|ing)?|electric shock|shock(ed)?|"
                         r"swollen battery|battery (swell|bulg)\w*|explod\w*|spark(s|ing)?|injur\w*|hurt|"
                         r"bleeding|food poisoning|chemical|toxic)\b", re.I),
    "harassment": re.compile(r"\b(harass\w*|abus(e|ed|ive)|threaten\w*|molest\w*|misbehav\w*|"
                             r"touched me|stalk\w*|gaali)\b", re.I),
    "repeat_words": re.compile(r"(again|third time|3rd time|second time|already (complained|told|called)|"
                               r"so many times|multiple times|baar baar|kitni baar)", re.I),
}
COMP_WORDS = re.compile(r"(compensat\w*|refund|money back|pay me|damages|cashback|discount)", re.I)


@dataclass
class IntentResult:
    label: str
    category: str
    group: str
    confidence: float
    complexity: str
    signals: list[str] = field(default_factory=list)
    top: list[tuple[str, float]] = field(default_factory=list)
    score: float = 0.0
    source: str = "classifier"
    guess: str | None = None

    def public(self) -> dict[str, Any]:
        return {"label": self.label, "category": self.category, "confidence": round(self.confidence, 3),
                "complexity": self.complexity, "signals": self.signals}


HARD_L3 = {"legal_threat", "fraud", "safety", "harassment", "human_request", "sensitive_data"}
HARD_L2 = {"high_value", "multi_intent", "comp_above_cap"}


def complexity(text: str, top: list[tuple[str, float]], *, order: dict[str, Any] | None,
               prior_labels: list[str], risk: float | None, pii_types: list[str],
               comp_cap: int | None) -> tuple[str, list[str], float]:
    sig: list[str] = []
    score = 0.0
    if len(top) > 1 and top[0][1] >= 0.3 and top[1][1] >= 0.25 and \
            BY_LABEL[top[0][0]].group != BY_LABEL[top[1][0]].group:
        sig.append("multi_intent"); score += 1.0
    anger_hits = len(LEX["anger"].findall(text))
    letters = [c for c in text if c.isalpha()]
    caps = sum(c.isupper() for c in letters) / max(1, len(letters))
    if anger_hits >= 1 or (caps > 0.6 and len(letters) > 12) or text.count("!") >= 3:
        sig.append("anger"); score += 0.6 + 0.3 * min(anger_hits, 3)
    for k in ("legal_threat", "fraud", "human_request", "safety", "harassment"):
        if LEX[k].search(text):
            sig.append(k); score += 2.0
    if {"CARD", "OTP", "AADHAAR", "PAN"} & set(pii_types):
        sig.append("sensitive_data"); score += 2.0
    if order and float(order.get("item_price", 0)) > 25_000:
        sig.append("high_value"); score += 1.0
    if LEX["repeat_words"].search(text) or (prior_labels and prior_labels.count(top[0][0]) >= 2):
        sig.append("repeat_contact"); score += 0.5
    from .guardrails import extract_amounts  # local import to avoid cycle
    amts = extract_amounts(text)
    if amts and COMP_WORDS.search(text) and max(amts) > (comp_cap if comp_cap is not None else 200):
        sig.append("comp_above_cap"); score += 1.0
    if risk is not None and risk >= 0.2:
        sig.append("historical_risk"); score += 0.3
    if len(text.split()) > 60:
        sig.append("long_message"); score += 0.4
    is_complex = bool(set(sig) & (HARD_L3 | HARD_L2)) or score >= 1.0
    return ("complex" if is_complex else "simple"), sig, round(score, 2)


_CLF: IntentClassifier | None = None


def get_classifier() -> IntentClassifier:
    global _CLF
    if _CLF is None:
        _CLF = IntentClassifier().train()
    return _CLF


def classify(text: str, *, order: dict[str, Any] | None = None, prior_labels: list[str] | None = None,
             case_stats: dict[str, Any] | None = None, pii_types: list[str] | None = None,
             gate: float = 0.8) -> IntentResult:
    clf = get_classifier()
    top = clf.predict_proba(text)
    label, conf = top[0]
    d = BY_LABEL[label]
    risk = None
    if case_stats:
        risk = case_stats.get("sub_categories", {}).get(label, {}).get("risk")
    from .guardrails import compensation_cap
    cap = compensation_cap(order["item_price"]) if order else None
    cx, sig, score = complexity(text, top, order=order, prior_labels=prior_labels or [], risk=risk,
                                pii_types=pii_types or [], comp_cap=cap)
    res = IntentResult(label=label, category=d.category, group=d.group, confidence=conf, complexity=cx,
                       signals=sig, top=top, score=score)
    if conf < gate:
        res.guess = label
    return res


def apply_llm_label(res: IntentResult, label: str, conf: float) -> IntentResult:
    d = BY_LABEL[label]
    res.label, res.category, res.group, res.confidence, res.source = label, d.category, d.group, conf, "llm3-zero-shot"
    res.guess = None
    return res


def mark_unclear(res: IntentResult) -> IntentResult:
    res.guess = res.guess or res.label
    res.label = "unclear"
    res.complexity = "complex"
    if "low_intent_confidence" not in res.signals:
        res.signals.append("low_intent_confidence")
    return res


__all__ = ["IntentClassifier", "IntentResult", "classify", "get_classifier", "apply_llm_label",
           "mark_unclear", "LABELS"]
