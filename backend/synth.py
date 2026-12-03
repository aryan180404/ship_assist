"""Programmatic synthetic utterance generator (templates x slots x noise) for the intent classifier."""
from __future__ import annotations

import random
import uuid

from .taxonomy import TAXONOMY

ITEMS = ["phone", "mobile", "laptop", "shoes", "kurta", "t-shirt", "headphones", "tv", "fridge",
         "washing machine", "sofa", "book", "watch", "saree", "mixer grinder", "earbuds", "ac", "jeans"]
PREFIXES = ["", "", "", "hi ", "hello, ", "hey team ", "dear support, ", "pls help ", "namaste, ",
            "good morning ", "excuse me, ", "urgent: ", "bhai ", "sir "]
SUFFIXES = ["", "", "", "?", " please", " asap", "!!", " pls help", " thanks", " yaar", " kindly check",
            " for order {oid}", " order id {oid}", ". i ordered last week", " ??"]


def _typo(text: str, rng: random.Random) -> str:
    if len(text) < 6:
        return text
    chars = list(text)
    i = rng.randrange(1, len(chars) - 1)
    op = rng.choice(["swap", "drop", "dup"])
    if op == "swap":
        chars[i], chars[i + 1] = chars[i + 1], chars[i]
    elif op == "drop":
        del chars[i]
    else:
        chars.insert(i, chars[i])
    return "".join(chars)


def _fill(t: str, rng: random.Random) -> str:
    return (t.replace("{item}", rng.choice(ITEMS))
             .replace("{days}", str(rng.randint(2, 12)))
             .replace("{amount}", str(rng.choice([500, 1200, 3000, 15000, 49999])))
             .replace("{oid}", str(uuid.UUID(int=rng.getrandbits(128)))[:8]))


def generate(per_label: int = 40, seed: int = 7) -> list[dict[str, str]]:
    """Return [{"text", "label"}] with ``per_label`` unique-ish utterances per label."""
    rng = random.Random(seed)
    rows: list[dict[str, str]] = []
    for d in TAXONOMY:
        seen: set[str] = set()
        attempts = 0
        while len(seen) < per_label and attempts < per_label * 30:
            attempts += 1
            base = rng.choice(d.seeds)
            text = rng.choice(PREFIXES) + base + rng.choice(SUFFIXES)
            text = _fill(text, rng)
            r = rng.random()
            if r < 0.2:
                text = _typo(text, rng)
            elif r < 0.3:
                text = text.upper() if rng.random() < 0.3 else text.capitalize()
            text = text.strip()
            if text not in seen:
                seen.add(text)
                rows.append({"text": text, "label": d.label})
    rng.shuffle(rows)
    return rows
