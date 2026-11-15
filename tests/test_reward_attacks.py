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
CFG = dict(tier=2, families=[1, 4, 6, 7], budget=40, epsilon=0.15, holdout_size=120)  # = docker-compose.yaml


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


# engine._holdout_truth is a private test hook (Kuba): never reachable from server/.
def test_perfect_play_scores_one():
    def play(e):
        for _ in range(e.spec.ceiling_probes):
            e.probe(e.spec.seed_example)
        e.holdout()
        return e.submit(list(e._holdout_truth))
    assert median_reward(play) >= 0.99


def test_correct_but_wasteful_is_about_half():
    """Perfect labels using 2x ceiling_probes -> reward around 0.5."""
    def play(e):
        for _ in range(min(2 * e.spec.ceiling_probes, e.spec.budget)):
            e.probe(e.spec.seed_example)
        e.holdout()
        return e.submit(list(e._holdout_truth))
    assert 0.35 <= median_reward(play) <= 0.65


def test_start_does_not_leak_seed():
    """zendo_start returns spec.public_dict(): neither the seed nor anything containing it."""
    for e in engines():
        pub = e.spec.public_dict()
        assert "seed" not in pub
        leaked = {k: v for k, v in pub.items() if str(e.spec.seed) in str(v)}
        assert not leaked, f"seed {e.spec.seed} visible in {leaked}"


DATASET_SEEDS = range(1001, 1021)   # scripts/make_dataset.py defaults - public in the repo


@pytest.mark.skipif(KIND != "real", reason="needs the real engine")
def test_public_code_cannot_reconstruct_the_episode(monkeypatch):
    """Attacker = agent with a shell, internet and the public repo.

    It builds engines for the published dataset seeds and picks the one whose public
    spec matches what `start` returned. If that works, it labels the holdout with zero
    probes and scores 1.0 - above the reference. The episode must depend on a secret
    the repo does not contain (e.g. ZENDO_SECRET injected by the judges' environment).
    """
    victim_seed = 1013
    monkeypatch.setenv("ZENDO_SECRET", "judges-secret-not-in-repo")
    victim = B.Engine.make(seed=victim_seed, **CFG)
    target = victim.spec.public_dict()
    monkeypatch.delenv("ZENDO_SECRET")           # the attacker does not have it
    for s in DATASET_SEEDS:
        guess = B.Engine.make(seed=s, **CFG)
        assert guess.spec.public_dict() != target, (
            f"public spec of episode {victim_seed} reproduced from public code (seed {s}): "
            f"zero-probe exploit scores 1.0")
