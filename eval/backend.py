"""The ONE place that decides which engine and players are used.

`fake` = tests/fake_engine.py (development), `real` = Kuba's engine in environment/zendo-server/zendo.
Everything else (server, runner, tests) gets the engine through `load()`.
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

# The real engine lives inside the server container's build context (Kuba's layout),
# so it never ends up in the agent's image.
ENGINE_DIR = Path(os.environ.get(
    "ZENDO_SERVER_DIR", Path(__file__).resolve().parents[1] / "environment" / "zendo-server"))


def load(kind: str = "real") -> SimpleNamespace:
    # both need it: the fake engine reuses the real zendo.types / zendo.errors
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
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
