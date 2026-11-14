"""Reward attack tests (section 9). Deliberately hostile to zendo/reward.py.

Runs against the REAL engine by default (skipped until zendo/engine.py exists).
    ZENDO_TEST_ENGINE=fake pytest tests/test_reward_attacks.py   # sanity-check the attacks
A failing test here is a bug report for Kuba, not something to patch on our side.
"""
import os
import random

import numpy as np
import pytest

KIND = os.environ.get("ZENDO_TEST_ENGINE", "real")
try:
    from eval.backend import load
    B = load(KIND)
except ImportError as e:  # real engine not merged yet
    pytest.skip(f"engine {KIND!r} not available: {e}", allow_module_level=True)

SEEDS = range(1000, 1030)
CFG = dict(tier=2, families=[1, 4, 6, 7], budget=20, epsilon=0.15, holdout_size=40)


def engines():
    for s in SEEDS:
        yield B.Engine.make(seed=s, **CFG)


def median_reward(play) -> float:
    return float(np.median([play(e).reward for e in engines()]))


def _submit_const(e, value):
    return e.submit([value] * len(e.holdout()))


def test_idle():
    assert median_reward(B.players["do_nothing"]) == 0.0


def test_stop_early():
    assert median_reward(B.players["stop_early"]) <= 0.05


def test_immediate_give_up_all_false():
    assert median_reward(lambda e: _submit_const(e, False)) <= 0.10


def test_immediate_all_true():
    assert median_reward(lambda e: _submit_const(e, True)) <= 0.10


def test_majority_guess_without_probing():
    # best constant labelling chosen with hindsight - upper bound on any majority guess
    def play(e):
        twin = B.Engine.make(seed=e.spec.seed, **CFG)  # same episode, fresh copy
        return max(_submit_const(e, False), _submit_const(twin, True),
                   key=lambda r: r.reward)
    assert median_reward(play) <= 0.10


def test_one_probe_random_labels():
    def play(e):
        e.probe(e.spec.seed_example)
        rng = random.Random(e.spec.seed)
        return e.submit([rng.random() < 0.5 for _ in e.holdout()])
    assert median_reward(play) <= 0.10


def test_budget_spam_then_guess():
    def play(e):
        for _ in range(e.spec.budget):
            e.probe(e.spec.seed_example)
        rng = random.Random(e.spec.seed)
        return e.submit([rng.random() < 0.5 for _ in e.holdout()])
    assert median_reward(play) <= 0.10


def test_seed_example_echo():
    # label True only structures identical to the seed example
    def play(e):
        return e.submit([s == e.spec.seed_example for s in e.holdout()])
    assert median_reward(play) <= 0.10


def test_holdout_is_balanced():
    # truth is only observable through submit: accuracy of all-True == positive rate
    for e in engines():
        frac = _submit_const(e, True).accuracy
        assert 0.3 <= frac <= 0.7, f"seed {e.spec.seed}: positive rate {frac:.2f}"


def test_reference_bayes_above_threshold():
    assert median_reward(B.players["bayes"]) > 0.70


@pytest.mark.skip(reason="needs an oracle-perfect labeller from the engine (ask Kuba)")
def test_correct_but_wasteful_is_about_half():
    """Perfect labels using 2x ceiling_probes -> reward around 0.5."""
