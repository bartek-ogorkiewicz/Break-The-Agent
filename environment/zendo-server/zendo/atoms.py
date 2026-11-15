# -*- coding: utf-8 -*-
"""Atomy: dziewiec rodzin predykatow nad struktura, dedup i pruning."""
from __future__ import annotations

from typing import Callable

import numpy as np

from .space import ATTR_VALS, MAXLEN, Struct, attr_of

FAMILY_NAMES = {
    1: "dlugosc",
    2: "licznosc",
    3: "roznorodnosc",
    4: "pozycja",
    5: "ekstremum",
    6: "sasiedztwo",
    7: "monotonicznosc",
    8: "arytmetyka",
    9: "implikacja",
}

# Opisy po ANGIELSKU — ida wprost do promptu agenta.
FAMILY_DESC_EN = {
    1: "length of the sequence (equality, inequality, parity)",
    2: "count of blocks with a given attribute value (>=, =, <=)",
    3: "number of distinct values of an attribute; all equal; all different",
    4: "property of the first or last block; relation between first and last",
    5: "property of the extreme block (maximum or minimum size)",
    6: "relation between adjacent blocks; existence of a given adjacent pair",
    7: "monotonicity of sizes from left to right",
    8: "arithmetic of the sum of sizes (parity, divisibility, threshold)",
    9: "implication between attributes (every X has Y / no X is Y)",
}


class Atom:
    __slots__ = ("family", "name", "fn")

    def __init__(self, family: int, name: str, fn: Callable[[Struct], bool]):
        self.family = family
        self.name = name
        self.fn = fn

    def __repr__(self) -> str:
        return f"Atom(f{self.family}, {self.name!r})"


def _leftmost_max(s: Struct):
    m = max(b[2] for b in s)
    for b in s:
        if b[2] == m:
            return b
    raise AssertionError("nieosiagalne")


def build_atoms(families: set[int]) -> list[Atom]:
    out: list[Atom] = []

    def add(fam: int, name: str, fn):
        if fam in families:
            out.append(Atom(fam, name, fn))

    # 1. dlugosc
    for k in range(1, MAXLEN + 1):
        add(1, f"n = {k}", lambda s, k=k: len(s) == k)
    for k in range(2, MAXLEN + 1):
        add(1, f"n >= {k}", lambda s, k=k: len(s) >= k)
    for k in range(1, MAXLEN):
        add(1, f"n <= {k}", lambda s, k=k: len(s) <= k)
    add(1, "n parzyste", lambda s: len(s) % 2 == 0)
    add(1, "n nieparzyste", lambda s: len(s) % 2 == 1)

    # 2. licznosc
    for attr, vals in ATTR_VALS.items():
        for v in vals:
            for k in range(0, MAXLEN + 1):
                add(2, f"#({attr}={v}) >= {k}",
                    lambda s, a=attr, v=v, k=k:
                    sum(1 for b in s if attr_of(b, a) == v) >= k)
                add(2, f"#({attr}={v}) = {k}",
                    lambda s, a=attr, v=v, k=k:
                    sum(1 for b in s if attr_of(b, a) == v) == k)
                add(2, f"#({attr}={v}) <= {k}",
                    lambda s, a=attr, v=v, k=k:
                    sum(1 for b in s if attr_of(b, a) == v) <= k)

    # 3. roznorodnosc
    for attr in ATTR_VALS:
        for k in (1, 2, 3):
            add(3, f"|roznych {attr}| = {k}",
                lambda s, a=attr, k=k: len({attr_of(b, a) for b in s}) == k)
        add(3, f"wszystkie {attr} rowne",
            lambda s, a=attr: len({attr_of(b, a) for b in s}) == 1)
        add(3, f"wszystkie {attr} rozne",
            lambda s, a=attr: len({attr_of(b, a) for b in s}) == len(s))

    # 4. pozycja
    for attr, vals in ATTR_VALS.items():
        for v in vals:
            add(4, f"pierwszy ma {attr}={v}",
                lambda s, a=attr, v=v: attr_of(s[0], a) == v)
            add(4, f"ostatni ma {attr}={v}",
                lambda s, a=attr, v=v: attr_of(s[-1], a) == v)
        add(4, f"pierwszy i ostatni maja ten sam {attr}",
            lambda s, a=attr: attr_of(s[0], a) == attr_of(s[-1], a))

    # 5. ekstremum
    for k in (1, 2, 3):
        add(5, f"max rozmiar = {k}", lambda s, k=k: max(b[2] for b in s) == k)
        add(5, f"max rozmiar >= {k}", lambda s, k=k: max(b[2] for b in s) >= k)
        add(5, f"min rozmiar = {k}", lambda s, k=k: min(b[2] for b in s) == k)
        add(5, f"min rozmiar >= {k}", lambda s, k=k: min(b[2] for b in s) >= k)
    for attr in ("kolor", "ksztalt"):
        for v in ATTR_VALS[attr]:
            add(5, f"skrajnie lewy klocek o max rozmiarze ma {attr}={v}",
                lambda s, a=attr, v=v: attr_of(_leftmost_max(s), a) == v)

    # 6. sasiedztwo
    for attr in ATTR_VALS:
        add(6, f"zadne dwa sasiednie nie dziela {attr}",
            lambda s, a=attr: all(attr_of(s[i], a) != attr_of(s[i + 1], a)
                                  for i in range(len(s) - 1)))
        add(6, f"istnieja dwa sasiednie dzielace {attr}",
            lambda s, a=attr: any(attr_of(s[i], a) == attr_of(s[i + 1], a)
                                  for i in range(len(s) - 1)))
    for attr, vals in ATTR_VALS.items():
        for v1 in vals:
            for v2 in vals:
                add(6, f"istnieje sasiedztwo {attr}: {v1} tuz przed {v2}",
                    lambda s, a=attr, v1=v1, v2=v2: any(
                        attr_of(s[i], a) == v1 and attr_of(s[i + 1], a) == v2
                        for i in range(len(s) - 1)))

    # 7. monotonicznosc
    add(7, "rozmiary nie malejaco",
        lambda s: all(s[i][2] <= s[i + 1][2] for i in range(len(s) - 1)))
    add(7, "rozmiary nie rosnaco",
        lambda s: all(s[i][2] >= s[i + 1][2] for i in range(len(s) - 1)))
    add(7, "rozmiary scisle rosnaco",
        lambda s: all(s[i][2] < s[i + 1][2] for i in range(len(s) - 1)))
    add(7, "rozmiary scisle malejaco",
        lambda s: all(s[i][2] > s[i + 1][2] for i in range(len(s) - 1)))

    # 8. arytmetyka
    add(8, "suma rozmiarow parzysta", lambda s: sum(b[2] for b in s) % 2 == 0)
    add(8, "suma rozmiarow nieparzysta", lambda s: sum(b[2] for b in s) % 2 == 1)
    add(8, "suma rozmiarow podzielna przez 3",
        lambda s: sum(b[2] for b in s) % 3 == 0)
    for k in range(2, 3 * MAXLEN + 1):
        add(8, f"suma rozmiarow >= {k}", lambda s, k=k: sum(b[2] for b in s) >= k)
        add(8, f"suma rozmiarow = {k}", lambda s, k=k: sum(b[2] for b in s) == k)

    # 9. implikacja
    for aA, valsA in ATTR_VALS.items():
        for vA in valsA:
            for aB, valsB in ATTR_VALS.items():
                if aB == aA:
                    continue
                for vB in valsB:
                    add(9, f"kazdy ({aA}={vA}) ma {aB}={vB}",
                        lambda s, aA=aA, vA=vA, aB=aB, vB=vB: all(
                            attr_of(b, aB) == vB for b in s
                            if attr_of(b, aA) == vA))
                    add(9, f"zaden ({aA}={vA}) nie ma {aB}={vB}",
                        lambda s, aA=aA, vA=vA, aB=aB, vB=vB: all(
                            attr_of(b, aB) != vB for b in s
                            if attr_of(b, aA) == vA))

    return out


def atom_matrix(atoms: list[Atom], sample: list[Struct]) -> np.ndarray:
    """(A x S) bool — wartosc kazdego atomu na kazdej strukturze probki."""
    m = np.zeros((len(atoms), len(sample)), dtype=bool)
    for i, a in enumerate(atoms):
        fn = a.fn
        m[i] = [fn(s) for s in sample]
    return m


def dedup_atoms(atoms: list[Atom], sig: np.ndarray,
                min_rate: float = 0.03) -> tuple[list[Atom], np.ndarray]:
    """Usuwa atomy prawie-stale i semantycznie zduplikowane.

    Atom o czestosci 0,001 (np. "suma rozmiarow = 17") jest formalnie
    informatywny, ale struktury odrozniajace go od stalej sa tak rzadkie,
    ze identyfikacja reguly staje sie zle postawiona — i to psuje sufit,
    a nie model.
    """
    S = sig.shape[1]
    keep: list[int] = []
    seen: set[bytes] = set()
    for i in range(len(atoms)):
        row = sig[i]
        rate = float(row.sum()) / S
        if rate < min_rate or rate > 1.0 - min_rate:
            continue
        key = np.packbits(row).tobytes()
        if key in seen:
            continue
        seen.add(key)
        keep.append(i)
    return [atoms[i] for i in keep], sig[keep]
