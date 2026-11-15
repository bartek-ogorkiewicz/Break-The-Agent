# -*- coding: utf-8 -*-
"""ZendoEngine — jeden epizod. Jedyna klasa, ktorej dotyka server/ i eval/."""
from __future__ import annotations

import hashlib
import os
import random
import secrets

import numpy as np

from .atoms import FAMILY_DESC_EN, atom_matrix, build_atoms, dedup_atoms
from .errors import (BudgetExhausted, EpisodeClosed, HoldoutNotRequested,
                     InvalidStructure, LabelCountMismatch)
from .hypotheses import (HSpace, build_hspace, draw_rule, information_floor)
from .oracle import Oracle
from .reward import build_holdout, compute_reward
from .space import (MAXLEN, fmt_struct, parse_struct, random_struct,
                    reference_sample)
from .types import EpisodeResult, EpisodeSpec, ProbeResult

ALL_FAMILIES = [1, 2, 3, 4, 5, 6, 7, 8, 9]


# Sekret klucza identyfikatora. Bez niego losowy na proces: wtedy episode_id
# nie niesie ZADNEJ informacji o ziarnie. Ustawiony — identyfikator jest
# deterministyczny, czego potrzebuja testy odtwarzalnosci.
_ID_SECRET = os.environ.get("ZENDO_ID_SECRET", "").encode() or secrets.token_bytes(32)


def _episode_id(seed: int, tier: int, families: list[int],
                epsilon: float) -> str:
    """Identyfikator epizodu, ktorego nie da sie odwrocic do ziarna.

    Poprzednia wersja uzywala golego blake2s bez klucza. Przy ziarnach z
    malego zakresu to nie jest zabezpieczenie, tylko ozdoba: atakujacy z
    publicznym kodem odwraca taki skrot przez przeszukanie zakresu w 0,001 s,
    odtwarza regule i inkasuje nagrode 1,0 przy zerze sond.

    Klucz to warunek konieczny, ale NIE wystarczajacy — patrz uwaga o
    entropii ziarna w make_dataset.py. Sam seed_example tez jest wyrocznia
    na ziarno, jesli zakres ziaren jest maly.
    """
    raw = f"{seed}|{tier}|{sorted(families)}|{epsilon:.6f}".encode()
    return "ep-" + hashlib.blake2s(raw, key=_ID_SECRET, digest_size=6).hexdigest()

_GRAMMAR_TEMPLATE = """\
HIDDEN-RULE INDUCTION

A structure is a sequence of 1 to {maxlen} blocks, ordered left to right.
Each block is written as three characters: colour + shape + size.
  colour: R (red)      | G (green)  | B (blue)
  shape:  T (triangle) | S (square) | C (circle)
  size:   1 (small)    | 2 (medium) | 3 (large)
A structure is written as blocks separated by single spaces, e.g. "RT2 GS1 BC3".
The empty structure is not allowed.

I have one hidden rule. {rule_shape}
The atom comes from one of these families:
{families}

THE ORACLE IS NOISY. Each answer is flipped, independently, with probability
{epsilon:.2f}. A single answer therefore never rules a hypothesis out for good.

You have a budget of {budget} probes. Each probe is one structure; I reply
true or false. When you are ready, request the holdout set and return one
label per structure, in the same order. Your score combines how accurate
those labels are with how few probes you used.

One structure that SATISFIES the rule: {seed_example}
"""

_SHAPE = {
    1: "The rule is exactly one atom.",
    2: "The rule is one atom, or a conjunction (AND) of two atoms.",
    3: ("The rule is one atom, its negation, or two atoms combined with "
        "AND, OR or AND NOT."),
}


class ZendoEngine:
    """Jeden epizod gry. Nie jest wspoldzielony miedzy sesjami."""

    # ------------------------------------------------------------------ init
    @classmethod
    def make(cls, seed: int, tier: int = 2,
             families: list[int] | None = None,
             budget: int = 20, epsilon: float = 0.15,
             holdout_size: int = 120) -> "ZendoEngine":
        return cls(seed=seed, tier=tier,
                   families=sorted(families) if families else ALL_FAMILIES,
                   budget=budget, epsilon=epsilon, holdout_size=holdout_size)

    def __init__(self, seed: int, tier: int, families: list[int],
                 budget: int, epsilon: float, holdout_size: int):
        if tier not in (1, 2, 3):
            raise ValueError(f"tier musi byc 1, 2 albo 3; jest {tier}")
        bad = set(families) - set(ALL_FAMILIES)
        if bad:
            raise ValueError(f"nieznane rodziny atomow: {sorted(bad)}")

        # Trzy niezalezne strumienie losowe, wszystkie z jednego ziarna.
        rng_struct = random.Random(seed)
        rng_rule = random.Random(seed + 1)
        rng_hold = random.Random(seed + 2)

        sample = reference_sample(rng_struct)
        atoms = build_atoms(set(families))
        sig = atom_matrix(atoms, sample)
        atoms, sig = dedup_atoms(atoms, sig)
        self._H_full = build_hspace(atoms, sig, tier)

        k = draw_rule(self._H_full, rng_rule, sample)
        self._oracle = Oracle(self._H_full, k, epsilon, seed)

        seed_example = None
        for _ in range(200_000):
            s = random_struct(rng_struct)
            if self._oracle.truth(s):
                seed_example = s
                break
        if seed_example is None:
            raise RuntimeError("nie znaleziono przykladu zalazkowego")

        # Sufit liczymy PO przycieciu zalazkiem: przyklad pozytywny jest
        # czesc informacji, ktora agent dostaje za darmo.
        t_seed = self._H_full.atom_truth(seed_example)
        H_after_seed = self._H_full.filtered(t_seed, True)
        ceiling = information_floor(H_after_seed, epsilon)

        self._holdout_structs, self._holdout_truth = build_holdout(
            self._H_full, k, holdout_size, rng_hold)

        self._spec = EpisodeSpec(
            episode_id=_episode_id(seed, tier, families, epsilon),
            seed=seed, tier=tier, families=sorted(families), budget=budget,
            epsilon=float(epsilon), seed_example=fmt_struct(seed_example),
            grammar_text=_GRAMMAR_TEMPLATE.format(
                maxlen=MAXLEN, rule_shape=_SHAPE[tier],
                families="\n".join(f"  {n}. {FAMILY_DESC_EN[f]}"
                                   for n, f in enumerate(sorted(families), 1)),
                epsilon=epsilon, budget=budget,
                seed_example=fmt_struct(seed_example)),
            holdout_size=len(self._holdout_structs),
            ceiling_probes=ceiling)

        self._budget = budget
        self._used = 0
        self._closed = False
        self._holdout_served = False
        self._log: list[dict] = []
        self._result: EpisodeResult | None = None

    # ------------------------------------------------------------- interfejs
    @property
    def spec(self) -> EpisodeSpec:
        return self._spec

    def is_closed(self) -> bool:
        return self._closed

    def probe(self, structure: str) -> ProbeResult:
        if self._closed:
            raise EpisodeClosed("epizod jest zamkniety; probe() niedozwolone")
        if self._used >= self._budget:
            raise BudgetExhausted(
                f"budzet {self._budget} sond wyczerpany; pobierz holdout "
                f"i wyslij etykiety")
        s = parse_struct(structure)            # rzuca InvalidStructure
        answer, lied = self._oracle.answer(s)
        self._used += 1
        self._log.append({
            "n": self._used,
            "structure": fmt_struct(s),
            "answer": bool(answer),
            "truth": self._oracle.truth(s),
            "lied": bool(lied),
        })
        return ProbeResult(answer=bool(answer), probes_used=self._used,
                           probes_left=self._budget - self._used)

    def holdout(self) -> list[str]:
        self._holdout_served = True
        return [fmt_struct(s) for s in self._holdout_structs]

    def submit(self, labels: list[bool]) -> EpisodeResult:
        if self._closed:
            raise EpisodeClosed("epizod juz zamkniety; submit() tylko raz")
        if not self._holdout_served:
            raise HoldoutNotRequested(
                "najpierw pobierz zbior kontrolny przez holdout()")
        n = self._spec.holdout_size
        if len(labels) != n:
            raise LabelCountMismatch(
                f"oczekiwano {n} etykiet, dostano {len(labels)}")

        hits = sum(1 for a, b in zip(labels, self._holdout_truth)
                   if bool(a) == b)
        acc = hits / n
        reward, eff = compute_reward(acc, self._used,
                                     self._spec.ceiling_probes, n)
        self._closed = True
        self._result = EpisodeResult(
            reward=round(reward, 6), accuracy=round(acc, 6),
            efficiency=round(eff, 6), probes_used=self._used,
            ceiling_probes=self._spec.ceiling_probes, submitted=True,
            detail={
                "rule_name": self._oracle.rule_name,
                "rule_families": self._oracle.rule_families,
                "lies_told": self._oracle.lies_told,
                "holdout_positives": sum(self._holdout_truth),
            })
        return self._result

    def abandon(self) -> EpisodeResult:
        """Epizod bez deklaracji (gracz do-nothing albo wyczerpany czas)."""
        if self._closed:
            raise EpisodeClosed("epizod juz zamkniety")
        self._closed = True
        self._result = EpisodeResult(
            reward=0.0, accuracy=0.0, efficiency=0.0, probes_used=self._used,
            ceiling_probes=self._spec.ceiling_probes, submitted=False,
            detail={"rule_name": self._oracle.rule_name,
                    "rule_families": self._oracle.rule_families,
                    "lies_told": self._oracle.lies_told,
                    "reason": "no submission"})
        return self._result

    def transcript(self) -> dict:
        """Pelny log epizodu, JSON-serializowalny.

        Zawiera prawdziwa regule, wiec jest przeznaczony do results.json —
        NIGDY do odeslania agentowi.
        """
        return {
            "spec": self._spec.full_dict(),
            "rule_name": self._oracle.rule_name,
            "rule_families": self._oracle.rule_families,
            "probes": list(self._log),
            "lies_told": self._oracle.lies_told,
            "closed": self._closed,
            "result": self._result.full_dict() if self._result else None,
        }

    # ------------------------------------------------- dostep dla graczy
    def _reference_space(self) -> HSpace:
        """Tylko dla graczy referencyjnych w tym pakiecie."""
        return self._H_full
