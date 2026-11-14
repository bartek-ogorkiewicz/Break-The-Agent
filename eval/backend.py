"""The ONE place that decides which engine and players are used.

`fake` = tests/fake_engine.py (development), `real` = Kuba's zendo/ (after merge).
Everything else (server, runner, tests) gets the engine through `load()`.
"""
from types import SimpleNamespace


def load(kind: str = "real") -> SimpleNamespace:
    if kind == "fake":
        from tests.fake_engine import FakeEngine as Engine
        from tests import fake_players as players
    elif kind == "real":
        from zendo.engine import ZendoEngine as Engine
        from zendo import players
    else:
        raise ValueError(f"unknown engine kind: {kind!r} (expected 'real' or 'fake')")
    return SimpleNamespace(
        Engine=Engine,
        players={
            "bayes": players.play_bayes,
            "greedy": players.play_greedy,
            "random": players.play_random,
            "do_nothing": players.play_do_nothing,
            "stop_early": players.play_stop_early,
        },
    )
