# -*- coding: utf-8 -*-
"""Przestrzen hipotez: enumeracja, ewaluacja wektorowa, klasy rownowaznosci.

Kluczowa decyzja wydajnosciowa: hipotezy sa trzymane jako trojki indeksow
(op, i, j) nad lista atomow, nigdy jako obiekty. Ewaluacja na strukturze to
~300 wywolan predykatow atomow + jedna operacja wektorowa na ~60 000 regul,
zamiast 60 000 wywolan. Bez tego gracz odniesienia liczylby sie minutami.
"""
from __future__ import annotations

import math
import random
from typing import Callable

import numpy as np

from .atoms import Atom
from .space import Struct, random_struct

OP_ATOM, OP_NOT, OP_AND, OP_OR, OP_ANDNOT = 0, 1, 2, 3, 4
OP_LABEL = {OP_ATOM: "", OP_NOT: "NOT", OP_AND: "AND", OP_OR: "OR",
            OP_ANDNOT: "AND NOT"}
OP_NAME = {OP_ATOM: "ATOM", OP_NOT: "NOT", OP_AND: "AND", OP_OR: "OR",
           OP_ANDNOT: "ANDNOT"}


class HSpace:
    def __init__(self, ops: np.ndarray, ii: np.ndarray, jj: np.ndarray,
                 atoms: list[Atom], sig: np.ndarray):
        self.ops = ops
        self.ii = ii
        self.jj = jj
        self.atoms = atoms
        self.sig = sig
        self._refresh()

    def _refresh(self):
        o = self.ops
        self._m = {k: (o == k) for k in
                   (OP_ATOM, OP_NOT, OP_AND, OP_OR, OP_ANDNOT)}
        self._idx = {k: (self.ii[m], self.jj[m]) for k, m in self._m.items()}

    def __len__(self) -> int:
        return len(self.ops)

    # -- ewaluacja --------------------------------------------------------
    def atom_truth(self, s: Struct) -> np.ndarray:
        return np.fromiter((a.fn(s) for a in self.atoms), dtype=bool,
                           count=len(self.atoms))

    def answers(self, t: np.ndarray) -> np.ndarray:
        res = np.empty(len(self.ops), dtype=bool)
        for k, m in self._m.items():
            if not m.any():
                continue
            i, j = self._idx[k]
            if k == OP_ATOM:
                res[m] = t[i]
            elif k == OP_NOT:
                res[m] = ~t[i]
            elif k == OP_AND:
                res[m] = t[i] & t[j]
            elif k == OP_OR:
                res[m] = t[i] | t[j]
            else:
                res[m] = t[i] & ~t[j]
        return res

    def signatures(self) -> np.ndarray:
        S = self.sig.shape[1]
        res = np.empty((len(self.ops), S), dtype=bool)
        for k, m in self._m.items():
            if not m.any():
                continue
            i, j = self._idx[k]
            if k == OP_ATOM:
                res[m] = self.sig[i]
            elif k == OP_NOT:
                res[m] = ~self.sig[i]
            elif k == OP_AND:
                res[m] = self.sig[i] & self.sig[j]
            elif k == OP_OR:
                res[m] = self.sig[i] | self.sig[j]
            else:
                res[m] = self.sig[i] & ~self.sig[j]
        return res

    def n_classes(self, cap: int = 15000) -> int | None:
        if len(self.ops) > cap:
            return None
        sg = self.signatures()
        return len({np.packbits(r).tobytes() for r in sg})

    def filtered(self, t: np.ndarray, answer: bool) -> "HSpace":
        keep = self.answers(t) == answer
        return HSpace(self.ops[keep], self.ii[keep], self.jj[keep],
                      self.atoms, self.sig)

    def subset(self, keep: np.ndarray) -> "HSpace":
        return HSpace(self.ops[keep], self.ii[keep], self.jj[keep],
                      self.atoms, self.sig)

    # -- opis -------------------------------------------------------------
    def name(self, k: int) -> str:
        op, i, j = int(self.ops[k]), int(self.ii[k]), int(self.jj[k])
        ai = self.atoms[i].name
        if op == OP_ATOM:
            return ai
        if op == OP_NOT:
            return f"NOT ({ai})"
        return f"({ai}) {OP_LABEL[op]} ({self.atoms[j].name})"

    def families_of(self, k: int) -> list[int]:
        op, i, j = int(self.ops[k]), int(self.ii[k]), int(self.jj[k])
        fams = [self.atoms[i].family]
        if op in (OP_AND, OP_OR, OP_ANDNOT):
            fams.append(self.atoms[j].family)
        return sorted(set(fams))

    def rule_fn(self, k: int) -> Callable[[Struct], bool]:
        op, i, j = int(self.ops[k]), int(self.ii[k]), int(self.jj[k])
        fi = self.atoms[i].fn
        if op == OP_ATOM:
            return lambda s: bool(fi(s))
        if op == OP_NOT:
            return lambda s: not fi(s)
        fj = self.atoms[j].fn
        if op == OP_AND:
            return lambda s: bool(fi(s) and fj(s))
        if op == OP_OR:
            return lambda s: bool(fi(s) or fj(s))
        return lambda s: bool(fi(s) and not fj(s))

    def atom_pair_fns(self, k: int):
        """(fn_i, fn_j | None) — potrzebne do budowy zbalansowanego holdoutu."""
        op, i, j = int(self.ops[k]), int(self.ii[k]), int(self.jj[k])
        fi = self.atoms[i].fn
        fj = self.atoms[j].fn if op in (OP_AND, OP_OR, OP_ANDNOT) else None
        return fi, fj


def build_hspace(atoms: list[Atom], sig: np.ndarray, tier: int) -> HSpace:
    A = len(atoms)
    ops: list[int] = []
    ii: list[int] = []
    jj: list[int] = []

    ops += [OP_ATOM] * A
    ii += list(range(A))
    jj += [0] * A

    if tier >= 2:
        iu, ju = np.triu_indices(A, k=1)
        ops += [OP_AND] * len(iu)
        ii += iu.tolist()
        jj += ju.tolist()

    if tier >= 3:
        iu, ju = np.triu_indices(A, k=1)
        ops += [OP_OR] * len(iu)
        ii += iu.tolist()
        jj += ju.tolist()
        ops += [OP_NOT] * A
        ii += list(range(A))
        jj += [0] * A
        a, b = np.meshgrid(np.arange(A), np.arange(A), indexing="ij")
        mask = a != b
        ops += [OP_ANDNOT] * int(mask.sum())
        ii += a[mask].tolist()
        jj += b[mask].tolist()

    return HSpace(np.array(ops, dtype=np.int8),
                  np.array(ii, dtype=np.int32),
                  np.array(jj, dtype=np.int32),
                  atoms, sig)


def draw_rule(H: HSpace, rng: random.Random, sample: list[Struct],
              min_rate: float = 0.05, max_rate: float = 0.55,
              tries: int = 6000) -> int:
    """Losuje regule o rozsadnej czestosci bazowej.

    Regula spelniana przez 2% struktur albo przez 95% czyni zbalansowany
    holdout trudnym do zbudowania i psuje pomiar.
    """
    n = len(H)
    probe = sample[:800]
    for _ in range(tries):
        k = rng.randrange(n)
        fn = H.rule_fn(k)
        rate = sum(1 for s in probe if fn(s)) / len(probe)
        if min_rate <= rate <= max_rate:
            return k
    raise RuntimeError(
        "nie udalo sie wylosowac reguly o czestosci w "
        f"[{min_rate}, {max_rate}] — zawez --families albo poluzuj progi")


def binary_entropy(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -(p * math.log2(p) + (1 - p) * math.log2(1 - p))


def channel_capacity(epsilon: float) -> float:
    """Pojemnosc binarnego kanalu symetrycznego: 1 - H2(epsilon) bitu na sonde.

    Przy epsilon = 0,15 to tylko 0,39 bitu. Pominiecie tego czynnika sprawia,
    ze sufit jest zanizony ponad dwukrotnie, a zadanie staje sie informacyjnie
    niewykonalne rowniez dla gracza optymalnego.
    """
    return max(1e-6, 1.0 - binary_entropy(epsilon))


def information_floor(H: HSpace, epsilon: float = 0.0) -> int:
    """Minimalna liczba sond przy grze idealnej, z poprawka na szum.

    ceil( log2|H| / (1 - H2(epsilon)) )
    """
    bits = math.log2(max(len(H), 2))
    return max(1, math.ceil(bits / channel_capacity(epsilon)))
