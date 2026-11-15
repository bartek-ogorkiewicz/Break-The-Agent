# -*- coding: utf-8 -*-
"""Zbior kontrolny i funkcja nagrody.

Dwa wymagania rubryki rzadza tym plikiem:
  * "doing nothing or stopping early earns little or no credit"
  * "completing the task well remains the best way to score"

Stad zbalansowany holdout. Gdyby 80% jego struktur nie spelnialo reguly,
samo odeslanie samych False dawaloby 0,8 trafnosci — i nagroda przeciekalaby
bez wykonania zadania. Przy podziale 50/50 kazda strategia niezalezna od
reguly siedzi na 0,5 trafnosci, co po korekcie na przypadek daje zero.
"""
from __future__ import annotations

import math
import random

from .hypotheses import HSpace
from .space import Struct, random_struct


def build_holdout(H: HSpace, rule_index: int, size: int,
                  rng: random.Random, pool_size: int = 60_000
                  ) -> tuple[list[Struct], list[bool]]:
    """Zbior kontrolny: dokladnie 50/50 pozytywow i negatywow.

    Struktury sa dobierane rownomiernie po kubelkach (a_i, a_j) — czyli po
    kombinacjach wartosci logicznych obu atomow reguly. Dzieki temu wsrod
    negatywow przewazaja przypadki brzegowe, gdzie jeden atom jest spelniony,
    a drugi nie. To wlasnie one odrozniaja prawdziwa regule od jej
    najblizszych konkurentek, wiec trafnosc na takim zbiorze jest dobrym
    przyblizeniem rownowaznosci semantycznej, a nie tylko dopasowania.
    """
    if size % 2 != 0:
        raise ValueError(f"holdout_size musi byc parzyste, jest {size}")
    rule = H.rule_fn(rule_index)
    fi, fj = H.atom_pair_fns(rule_index)

    pos_buckets: dict[tuple, list[Struct]] = {}
    neg_buckets: dict[tuple, list[Struct]] = {}
    half = size // 2
    cap = max(half, 8)

    for _ in range(pool_size):
        s = random_struct(rng)
        key = (bool(fi(s)),) if fj is None else (bool(fi(s)), bool(fj(s)))
        target = pos_buckets if rule(s) else neg_buckets
        b = target.setdefault(key, [])
        if len(b) < cap:
            b.append(s)
        if (sum(len(v) for v in pos_buckets.values()) >= half * 2
                and sum(len(v) for v in neg_buckets.values()) >= half * 2):
            break

    def take(buckets: dict[tuple, list[Struct]], want: int) -> list[Struct]:
        """Round-robin po kubelkach, zeby zadna kombinacja nie zdominowala."""
        out: list[Struct] = []
        keys = sorted(buckets.keys())
        idx = 0
        while len(out) < want and any(buckets[k] for k in keys):
            k = keys[idx % len(keys)]
            if buckets[k]:
                out.append(buckets[k].pop())
            idx += 1
        return out

    pos = take(pos_buckets, half)
    neg = take(neg_buckets, half)
    n = min(len(pos), len(neg))
    if n == 0:
        raise RuntimeError(
            "nie udalo sie zbudowac zbalansowanego holdoutu — regula jest "
            "zbyt rzadka albo zbyt czesta; zaostrz progi w draw_rule()")

    items = [(s, True) for s in pos[:n]] + [(s, False) for s in neg[:n]]
    rng.shuffle(items)
    return [s for s, _ in items], [lab for _, lab in items]


def efficiency(probes_used: int, ceiling_probes: int) -> float:
    """1,0 gdy agent zmiescil sie w limicie informacyjnym; potem spada 1/x."""
    c = max(1, ceiling_probes)
    return min(1.0, c / max(probes_used, c))


def chance_margin(holdout_size: int, sigmas: float = 2.0) -> float:
    """Ile ponad 0,5 musi dac trafnosc, zeby nie byla po prostu szczesciem.

    Przy zbalansowanym zbiorze losowe etykietowanie ma srednia 0,5 i odchylenie
    0,5/sqrt(K). Przy K = 40 to az 0,079, wiec rzut moneta siega 0,60 trafnosci
    w kilku procentach przebiegow — i bez tej poprawki inkasuje realna nagrode.
    Odejmujemy dwa odchylenia, czyli placimy tylko za przewage, ktorej nie da
    sie wytlumaczyc przypadkiem.
    """
    return sigmas * 0.5 / math.sqrt(max(holdout_size, 1))


def compute_reward(accuracy: float, probes_used: int, ceiling_probes: int,
                   holdout_size: int) -> tuple[float, float]:
    """Zwraca (reward, efficiency).

        m      = 2 * 0.5 / sqrt(K)                 # margines przypadku
        skill  = max(0, (acc - 0.5 - m) / (0.5 - m))
        reward = skill * efficiency

    Mianownik jest tak dobrany, zeby trafnosc 1,0 dawala dokladnie 1,0 —
    poprawka odcina szczescie, a nie obniza sufitu.
    """
    eff = efficiency(probes_used, ceiling_probes)
    m = chance_margin(holdout_size)
    denom = max(1e-9, 0.5 - m)
    skill = max(0.0, (accuracy - 0.5 - m) / denom)
    return min(1.0, skill) * eff, eff
