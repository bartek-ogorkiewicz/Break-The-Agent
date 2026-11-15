# -*- coding: utf-8 -*-
"""Zaszumiona wyrocznia: ukryta regula + klamstwo z prawdopodobienstwem epsilon.

Szum jest osia hipotezy projektu. Przy epsilon = 0 zadanie sprowadza sie do
twardej eliminacji hipotez, ktora agent z interpreterem rozwiazuje
mechanicznie. Przy epsilon > 0 pojedyncza odpowiedz nie moze juz usuwac
hipotezy na zawsze — trzeba prowadzic rozklad prawdopodobienstwa i rewidowac
go po sprzecznych obserwacjach.
"""
from __future__ import annotations

import random

from .hypotheses import HSpace
from .space import Struct


class Oracle:
    """Trzyma prawdziwa regule i odpowiada na sondy.

    RNG szumu jest ODDZIELNY od RNG struktur i konsumowany dokladnie raz na
    wywolanie answer(), w kolejnosci wywolan. Dzieki temu caly epizod jest
    odtwarzalny z samego ziarna.
    """

    def __init__(self, H: HSpace, rule_index: int, epsilon: float, seed: int):
        if not (0.0 <= epsilon <= 0.5):
            raise ValueError(f"epsilon musi byc w [0, 0.5], jest {epsilon}")
        self._H = H
        self._k = rule_index
        self._fn = H.rule_fn(rule_index)
        self.epsilon = float(epsilon)
        self._rng = random.Random(seed + 10_007)
        self._lies = 0
        self._asked = 0

    @property
    def rule_index(self) -> int:
        return self._k

    @property
    def rule_name(self) -> str:
        return self._H.name(self._k)

    @property
    def rule_families(self) -> list[int]:
        return self._H.families_of(self._k)

    @property
    def lies_told(self) -> int:
        return self._lies

    def truth(self, s: Struct) -> bool:
        """Prawda bez szumu. Do budowy holdoutu i do logow — NIGDY do agenta."""
        return bool(self._fn(s))

    def answer(self, s: Struct) -> tuple[bool, bool]:
        """Zwraca (odpowiedz_z_szumem, czy_sklamano)."""
        t = self.truth(s)
        lie = self._rng.random() < self.epsilon
        if lie:
            self._lies += 1
        self._asked += 1
        return ((not t) if lie else t), lie
