"""Stand-ins for zendo.players, so the runner works end-to-end on the fake engine.

Same signatures as section 4.5: each takes a fresh engine and plays a full episode.
They are NOT meant to be good players - only to exercise the pipeline.
"""
import random

from zendo.types import EpisodeResult
from tests.fake_engine import _parse, _rule


def _not_submitted(engine) -> EpisodeResult:
    s = engine.spec
    return EpisodeResult(reward=0.0, accuracy=0.0, efficiency=0.0, probes_used=0,
                         ceiling_probes=s.ceiling_probes, submitted=False, detail={})


def play_do_nothing(engine) -> EpisodeResult:
    return _not_submitted(engine)


def play_stop_early(engine) -> EpisodeResult:
    seed = _parse(engine.spec.seed_example)
    # "same as the seed example" heuristic: label True only exact copies
    return engine.submit([_parse(s) == seed for s in engine.holdout()])


def play_random(engine) -> EpisodeResult:
    rng = random.Random(engine.spec.seed)
    return engine.submit([rng.random() < 0.5 for _ in engine.holdout()])


def play_greedy(engine) -> EpisodeResult:
    # one probe per structure, trusts every answer
    hold = engine.holdout()
    n = min(engine.spec.budget, len(hold))
    labels = [engine.probe(s).answer for s in hold[:n]] + [False] * (len(hold) - n)
    return engine.submit(labels)


def play_bayes(engine) -> EpisodeResult:
    # the fake "knows" the fake rule after the ceiling number of probes
    for _ in range(engine.spec.ceiling_probes):
        engine.probe(engine.spec.seed_example)
    return engine.submit([_rule(_parse(s)) for s in engine.holdout()])
