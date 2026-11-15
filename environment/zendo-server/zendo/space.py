# -*- coding: utf-8 -*-
"""Przestrzen struktur TASMA."""
from __future__ import annotations

import random

from .errors import InvalidStructure
from .types import Block, Struct

COLORS = "RGB"
SHAPES = "TSC"
SIZES = (1, 2, 3)
MAXLEN = 6

ATTR_VALS: dict[str, list] = {
    "kolor": list(COLORS),
    "ksztalt": list(SHAPES),
    "rozmiar": list(SIZES),
}
ATTR_IDX = {"kolor": 0, "ksztalt": 1, "rozmiar": 2}


def attr_of(b: Block, attr: str):
    return b[ATTR_IDX[attr]]


def parse_struct(s: str) -> Struct:
    if not isinstance(s, str):
        raise InvalidStructure(f"oczekiwano tekstu, dostano {type(s).__name__}")
    toks = s.replace(",", " ").replace(";", " ").split()
    if not (1 <= len(toks) <= MAXLEN):
        raise InvalidStructure(
            f"struktura ma {len(toks)} klockow, dozwolone 1..{MAXLEN}")
    blocks: list[Block] = []
    for t in toks:
        t = t.strip().upper()
        if (len(t) != 3 or t[0] not in COLORS or t[1] not in SHAPES
                or t[2] not in "123"):
            raise InvalidStructure(
                f"niepoprawny klocek {t!r}; oczekiwano np. RT2 "
                f"(kolor RGB + ksztalt TSC + rozmiar 123)")
        blocks.append((t[0], t[1], int(t[2])))
    return tuple(blocks)


def fmt_struct(s: Struct) -> str:
    return " ".join(f"{c}{sh}{sz}" for c, sh, sz in s)


def random_struct(rng: random.Random) -> Struct:
    n = rng.randint(1, MAXLEN)
    return tuple(
        (rng.choice(COLORS), rng.choice(SHAPES), rng.choice(SIZES))
        for _ in range(n)
    )


def reference_sample(rng: random.Random, n_random: int = 1600) -> list[Struct]:
    """Wszystkie struktury dlugosci 1 i 2 + losowe dluzsze.

    Sluzy do deduplikacji atomow i do sprawdzania rownowaznosci semantycznej.
    """
    out: list[Struct] = []
    for c in COLORS:
        for sh in SHAPES:
            for sz in SIZES:
                out.append(((c, sh, sz),))
    for c1 in COLORS:
        for sh1 in SHAPES:
            for sz1 in SIZES:
                for c2 in COLORS:
                    for sh2 in SHAPES:
                        for sz2 in SIZES:
                            out.append(((c1, sh1, sz1), (c2, sh2, sz2)))
    for _ in range(n_random):
        n = rng.randint(3, MAXLEN)
        out.append(tuple(
            (rng.choice(COLORS), rng.choice(SHAPES), rng.choice(SIZES))
            for _ in range(n)
        ))
    return out
