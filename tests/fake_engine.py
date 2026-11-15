# Fake engine (instructions, section 6.2). Same protocol as zendo.engine.ZendoEngine,
# trivial rule ">= 2 red blocks". Used only to develop the server and the runner.
import random
from dataclasses import dataclass, field
from zendo.types import EpisodeSpec, ProbeResult, EpisodeResult
from zendo.errors import (InvalidStructure, BudgetExhausted, EpisodeClosed,
                          HoldoutNotRequested, LabelCountMismatch)

COLORS, SHAPES, SIZES = "RGB", "TSC", "123"


def _parse(s):
    toks = s.split()
    if not (1 <= len(toks) <= 6):
        raise InvalidStructure(f"długość {len(toks)}, dozwolone 1..6")
    for t in toks:
        if len(t) != 3 or t[0] not in COLORS or t[1] not in SHAPES or t[2] not in SIZES:
            raise InvalidStructure(f"zły klocek: {t!r}")
    return tuple((t[0], t[1], int(t[2])) for t in toks)


def _rule(blocks):                      # reguła atrapy
    return sum(1 for b in blocks if b[0] == "R") >= 2


def _rand_struct(rng):
    n = rng.randint(1, 6)
    return " ".join(rng.choice(COLORS) + rng.choice(SHAPES) + rng.choice(SIZES)
                    for _ in range(n))


class FakeEngine:
    @classmethod
    def make(cls, seed, tier=2, families=None, budget=20,
             epsilon=0.15, holdout_size=40):
        return cls(seed, tier, families or [1, 2], budget, epsilon, holdout_size)

    def __init__(self, seed, tier, families, budget, epsilon, holdout_size):
        self._rng_struct = random.Random(seed)
        self._rng_noise = random.Random(seed + 10_000)
        self._budget, self._used, self._closed = budget, 0, False
        self._holdout = None
        self._log = []
        seed_ex = next(s for s in (_rand_struct(self._rng_struct)
                                   for _ in range(10_000)) if _rule(_parse(s)))
        self._size = holdout_size
        self.spec = EpisodeSpec(
            episode_id=f"fake-{seed}", seed=seed, tier=tier,
            families=sorted(families), budget=budget, epsilon=epsilon,
            seed_example=seed_ex, grammar_text="ATRAPA: reguła to >=2 klocki R",
            holdout_size=holdout_size, ceiling_probes=6)

    def probe(self, structure):
        if self._closed:
            raise EpisodeClosed("epizod zamknięty")
        if self._used >= self._budget:
            raise BudgetExhausted(f"budżet {self._budget} wyczerpany")
        truth = _rule(_parse(structure))
        lie = self._rng_noise.random() < self.spec.epsilon
        ans = (not truth) if lie else truth
        self._used += 1
        self._log.append({"structure": structure, "truth": truth,
                          "answer": ans, "lied": lie})
        return ProbeResult(answer=ans, probes_used=self._used,
                           probes_left=self._budget - self._used)

    def holdout(self):
        if self._holdout is None:
            self._holdout = [_rand_struct(self._rng_struct) for _ in range(self._size)]
        return list(self._holdout)

    def submit(self, labels):
        if self._closed:
            raise EpisodeClosed("epizod już zamknięty")
        if self._holdout is None:
            raise HoldoutNotRequested("najpierw holdout()")
        if len(labels) != self._size:
            raise LabelCountMismatch(f"{len(labels)} zamiast {self._size}")
        truth = [_rule(_parse(s)) for s in self._holdout]
        acc = sum(1 for a, b in zip(labels, truth) if bool(a) == b) / self._size
        eff = min(1.0, self.spec.ceiling_probes / max(self._used,
                                                       self.spec.ceiling_probes))
        self._closed = True
        return EpisodeResult(reward=max(0.0, (acc - 0.5) / 0.5) * eff,
                             accuracy=acc, efficiency=eff, probes_used=self._used,
                             ceiling_probes=self.spec.ceiling_probes,
                             submitted=True, detail={"fake": True})

    # Private test hooks mirroring the real engine (NOT part of the contract, never used
    # by server/): engine._holdout_truth and engine._oracle.truth(s).
    @property
    def _holdout_truth(self):
        return [_rule(_parse(s)) for s in self.holdout()]

    @property
    def _oracle(self):
        class _O:
            truth = staticmethod(lambda s: _rule(_parse(s)))
        return _O

    def is_closed(self):
        return self._closed

    def transcript(self):
        return {"episode_id": self.spec.episode_id, "probes": self._log,
                "closed": self._closed}
