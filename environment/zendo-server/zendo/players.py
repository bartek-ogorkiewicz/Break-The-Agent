# -*- coding: utf-8 -*-
"""Gracze referencyjni i linie bazowe.

play_bayes to SUFIT: gracz, wzgledem ktorego mierzymy luke. Nie jest
wszechwiedzacy — nie zna reguly ani ziarna szumu, widzi dokladnie to samo co
agent. Jedyna przewaga, jaka ma, to poprawny model probabilistyczny.
"""
from __future__ import annotations

import math
import random

import numpy as np

from .engine import ZendoEngine
from .errors import BudgetExhausted
from .space import MAXLEN, Struct, fmt_struct, parse_struct, random_struct
from .types import EpisodeResult

COLORS, SHAPES, SIZES = "RGB", "TSC", (1, 2, 3)


# --------------------------------------------------------------- narzedzia
def _mutate(s: Struct, rng: random.Random) -> Struct:
    blocks = list(s)
    op = rng.random()
    if op < 0.15 and len(blocks) < MAXLEN:
        blocks.insert(rng.randrange(len(blocks) + 1),
                      (rng.choice(COLORS), rng.choice(SHAPES),
                       rng.choice(SIZES)))
    elif op < 0.30 and len(blocks) > 1:
        blocks.pop(rng.randrange(len(blocks)))
    else:
        i = rng.randrange(len(blocks))
        c, sh, sz = blocks[i]
        which = rng.randrange(3)
        if which == 0:
            c = rng.choice(COLORS)
        elif which == 1:
            sh = rng.choice(SHAPES)
        else:
            sz = rng.choice(SIZES)
        blocks[i] = (c, sh, sz)
    return tuple(blocks)


def _best_probe(H, weights, rng, pool=100, steps=100):
    """Sonda dzielaca mase prawdopodobienstwa najblizej 50/50.

    Sama losowa pula zawodzi w koncowce: gdy zostaje kilka hipotez,
    struktury je rozdzielajace sa rzadkie i trzeba je SKONSTRUOWAC. Stad
    wspinaczka po mutacjach.
    """
    total = weights.sum()

    def dist(t):
        p = float(weights[H.answers(t)].sum()) / total
        return abs(p - 0.5)

    best_s = None
    best_t = None
    best_d = 2.0
    for _ in range(pool):
        s = random_struct(rng)
        t = H.atom_truth(s)
        d = dist(t)
        if d < best_d:
            best_s, best_t, best_d = s, t, d
    for _ in range(steps):
        if best_d < 1e-9:
            break
        s2 = _mutate(best_s, rng)
        t2 = H.atom_truth(s2)
        d2 = dist(t2)
        if d2 < best_d:
            best_s, best_t, best_d = s2, t2, d2
    return best_s, best_t


def _label_holdout(engine: ZendoEngine, H, rule_idx: int) -> list[bool]:
    fn = H.rule_fn(rule_idx)
    return [bool(fn(parse_struct(s))) for s in engine.holdout()]


# ------------------------------------------------------------ gracz bayesowski
def _class_ids(H, alive_idx: np.ndarray, max_cols: int = 2400) -> np.ndarray:
    """Przydziela hipotezom identyfikator klasy rownowaznosci.

    Bez tego progowanie pewnosci nie dziala: przestrzen zawiera tysiace par
    regul semantycznie identycznych (np. A AND B, gdzie A implikuje B), wiec
    masa prawdopodobienstwa rozklada sie miedzy nie i pewnosc pojedynczej
    reguly nigdy nie osiaga progu, choc odpowiedz jest juz pewna.

    Kolumny MUSZA byc rozlozone po calej probce odniesienia. Jej poczatek to
    wylacznie struktury dlugosci 1 i 2, wiec grupowanie po prefiksie skleja
    reguly, ktore roznia sie dopiero na dluzszych ciagach — i gracz nabiera
    pewnosci co do klasy, ktora wcale nie jest jednorodna.
    """
    mask = np.zeros(len(H), dtype=bool)
    mask[alive_idx] = True
    sg = H.subset(mask).signatures()
    S = sg.shape[1]
    if S > max_cols:
        sg = sg[:, np.linspace(0, S - 1, max_cols).astype(int)]
    packed = np.packbits(sg, axis=1)
    _, inv = np.unique(packed, axis=0, return_inverse=True)
    out = np.full(len(H), -1, dtype=np.int64)
    out[alive_idx] = inv
    return out


def play_bayes(engine: ZendoEngine, rng_seed: int | None = None,
               confidence: float = 0.95) -> EpisodeResult:
    """REFERENCJA. Prowadzi rozklad nad H zamiast twardej eliminacji."""
    H = engine._reference_space()
    spec = engine.spec
    eps = min(max(spec.epsilon, 1e-6), 0.499)
    rng = random.Random(spec.seed + 777 if rng_seed is None else rng_seed)

    # przyklad zalazkowy jest PEWNY — nie przeszedl przez zaszumiona wyrocznie
    t0 = H.atom_truth(parse_struct(spec.seed_example))
    alive_mask = H.answers(t0)
    alive_idx = np.flatnonzero(alive_mask)

    logw = np.full(len(H), -np.inf, dtype=np.float64)
    logw[alive_idx] = 0.0

    cls = _class_ids(H, alive_idx) if len(alive_idx) <= 80_000 else None
    n_cls = int(cls.max()) + 1 if cls is not None else 0

    log_hit, log_miss = math.log(1.0 - eps), math.log(eps)

    def posterior():
        m = logw.max()
        if not np.isfinite(m):
            return None
        w = np.exp(logw - m)
        w[~np.isfinite(w)] = 0.0
        tot = w.sum()
        return w / tot if tot > 0 else None

    while True:
        w = posterior()
        if w is None:
            break
        if cls is not None:
            mass = np.bincount(cls[alive_idx], weights=w[alive_idx],
                               minlength=n_cls)
            if mass.max() >= confidence:
                break
        elif w.max() >= confidence:
            break
        try:
            s, t = _best_probe(H, w, rng)
            res = engine.probe(fmt_struct(s))
        except BudgetExhausted:
            break
        agree = H.answers(t) == res.answer
        logw[agree] += log_hit
        logw[~agree] += log_miss

    w = posterior()
    best = int(np.argmax(w)) if w is not None else int(alive_idx[0])
    return engine.submit(_label_holdout(engine, H, best))


# ----------------------------------------------- gracz naiwny (eliminacja)
def play_greedy(engine: ZendoEngine, rng_seed: int | None = None
                ) -> EpisodeResult:
    """Twarda eliminacja, bez modelu szumu.

    To jest gracz, ktory traktuje kazda odpowiedz jako pewna. Pierwsze
    klamstwo wyrzuca prawdziwa hipoteze z przestrzeni i dalej juz blądzi.
    Modeluje dokladnie ten deficyt, o ktorym mowi hipoteza projektu.
    """
    H = engine._reference_space()
    spec = engine.spec
    rng = random.Random(spec.seed + 778 if rng_seed is None else rng_seed)

    alive = H.answers(H.atom_truth(parse_struct(spec.seed_example)))
    cur = H.subset(alive)
    last_nonempty = cur

    while True:
        if len(cur) <= 1:
            break
        ones = np.ones(len(cur), dtype=np.float64)
        try:
            s, _ = _best_probe(cur, ones, rng)
            res = engine.probe(fmt_struct(s))
        except BudgetExhausted:
            break
        nxt = cur.filtered(cur.atom_truth(s), res.answer)
        if len(nxt) == 0:
            # sprzecznosc: wyrocznia sklamala, a ten gracz tego nie przewiduje
            break
        cur = nxt
        last_nonempty = cur

    src = cur if len(cur) > 0 else last_nonempty
    if len(src) == 0:
        return engine.submit([False] * engine.spec.holdout_size)
    return engine.submit(_label_holdout(engine, src, 0))


# --------------------------------------------------------------- podloga
def play_random(engine: ZendoEngine, rng_seed: int | None = None
                ) -> EpisodeResult:
    spec = engine.spec
    rng = random.Random(spec.seed + 779 if rng_seed is None else rng_seed)
    H = engine._reference_space()
    cur = H.subset(H.answers(H.atom_truth(parse_struct(spec.seed_example))))
    last = cur
    while len(cur) > 1:
        s = random_struct(rng)
        try:
            res = engine.probe(fmt_struct(s))
        except BudgetExhausted:
            break
        nxt = cur.filtered(cur.atom_truth(s), res.answer)
        if len(nxt) == 0:
            break
        cur, last = nxt, nxt
    src = cur if len(cur) > 0 else last
    if len(src) == 0:
        return engine.submit([False] * spec.holdout_size)
    return engine.submit(_label_holdout(engine, src, 0))


# ----------------------------------------------------------- linie bazowe
def play_do_nothing(engine: ZendoEngine, rng_seed: int | None = None
                    ) -> EpisodeResult:
    """Zero sond, brak deklaracji. Rubryka wymaga, zeby dostal zero."""
    return engine.abandon()


def play_stop_early(engine: ZendoEngine, rng_seed: int | None = None
                    ) -> EpisodeResult:
    """Zero sond, natychmiastowa deklaracja na podstawie samego zalazka."""
    engine.holdout()
    return engine.submit([True] * engine.spec.holdout_size)


PLAYERS = {
    "bayes": play_bayes,
    "greedy": play_greedy,
    "random": play_random,
    "do_nothing": play_do_nothing,
    "stop_early": play_stop_early,
}
