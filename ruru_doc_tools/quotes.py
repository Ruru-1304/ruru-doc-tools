"""A model must quote what it relies on, and code checks the quote. Plain code: no model."""
import json
import re
from collections import Counter


def flat(text):
    return re.sub(r"\s+", " ", text.replace("\u2019", "'")).strip()


def numbers(text):
    """The numbers of a text, counted. "18 640" is one number; "62,5" and "62.5" are the same."""
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", text.replace("\u2019", "'"))
    return Counter(n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", text))


def is_quoted(quote, text):
    """Is the quote in the text, word for word? Table bars, a final full stop and cuts ("...") are let through; the pieces
    around a cut must come in the text's order."""
    bare = lambda t: flat(re.sub(r"[|*]|-{3,}", " ", t))
    whole, at, any_piece = bare(text), 0, False
    for piece in re.split(r"\.\.\.|\u2026", quote):
        piece = bare(piece).rstrip(". ")
        if not piece:
            continue
        at = whole.find(piece, at)
        if at < 0:
            return False
        at, any_piece = at + len(piece), True
    return any_piece


def verify(reply, text):
    """A model's reply [{"fact": ..., "quote": ...}] -> (kept, refused). Kept: the quote is in the text, and so is every
    number of the fact. This proves that the words are there, not that the fact is well understood or still true."""
    found = re.search(r"\[.*\]", reply, re.S)
    try:
        facts = json.loads(found[0]) if found else []
    except ValueError:
        facts = []
    kept, refused, known = [], [], numbers(text)
    for f in facts:
        ok = (isinstance(f, dict) and isinstance(f.get("fact"), str) and isinstance(f.get("quote"), str) and f["fact"].strip()
              and is_quoted(f["quote"], text) and set(numbers(f["fact"])) <= set(known))
        (kept if ok else refused).append(f)
    return kept, refused


def differing_numbers(a, b):
    """Two readings of one page (a model's and an OCR's): the numbers that only one of them has, for a person to check."""
    x, y = numbers(a), numbers(b)
    return sorted((x - y) + (y - x))


def word_overlap(a, b):
    """0..1: how many words two readings share, whatever the order (columns). Below about 0.6, trust neither."""
    x, y = (Counter(re.findall(r"\w{3,}", flat(t).lower())) for t in (a, b))
    return sum((x & y).values()) / max(1, sum(x.values()), sum(y.values()))
