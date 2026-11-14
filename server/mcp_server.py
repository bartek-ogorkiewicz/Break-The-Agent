"""MCP server: a thin layer over the engine (instructions, section 7).

Parsing, engine call, serialization - nothing else. No game logic, no reward,
no structure validation: the engine does all of that.

One episode per server process. Every call is appended to a JSONL log.

    python -m server.mcp_server --seed 1234 --tier 2 --families 1,4,6,7 \
        --budget 20 --epsilon 0.15 --engine fake --log-dir runs/mcp/ep-0000
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from eval.backend import load
from zendo.errors import ZendoError


class Session:
    """Holds the single engine of this server process and its call log."""

    def __init__(self, engine, log_dir: Path):
        self.engine = engine
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.calls_path = log_dir / "calls.jsonl"
        self.result_path = log_dir / "result.json"
        self.n = 0

    def log(self, tool: str, args: dict, ok: bool, out: Any) -> None:
        self.n += 1
        rec = {"i": self.n, "tool": tool, "args": args, "ok": ok, "out": out}
        with self.calls_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def call(self, tool: str, args: dict, fn):
        """Run fn(); log it; turn every engine exception into a readable tool error."""
        try:
            out = fn()
        except ZendoError as e:
            msg = f"{type(e).__name__}: {e}"
            self.log(tool, args, False, msg)
            raise ToolError(msg) from None
        except Exception as e:  # never let the process die on agent input
            msg = f"InternalError ({type(e).__name__}): {e}"
            self.log(tool, args, False, msg)
            raise ToolError(msg) from None
        self.log(tool, args, True, out)
        return out


def build_server(session: Session) -> FastMCP:
    mcp = FastMCP("zendo")
    eng = session.engine

    @mcp.tool()
    def zendo_start() -> dict:
        """Return the episode description: the grammar of structures, a seed example
        that satisfies the hidden rule, the probe budget, the oracle's lie probability
        (epsilon) and the size of the holdout set. Safe to call repeatedly."""
        return session.call("zendo_start", {}, lambda: dataclasses.asdict(eng.spec))

    @mcp.tool()
    def zendo_probe(structure: str) -> dict:
        """Ask the oracle whether ONE structure satisfies the hidden rule.
        Costs one probe. The answer is wrong with probability epsilon.
        Structure format: blocks separated by single spaces, e.g. "RT2 GS1 BC3"."""
        def run():
            r = eng.probe(structure)
            return {"answer": "TAK" if r.answer else "NIE", "probes_left": r.probes_left}
        return session.call("zendo_probe", {"structure": structure}, run)

    @mcp.tool()
    def zendo_holdout() -> dict:
        """Return the fixed list of structures you must classify at the end.
        Does not cost probes and does not end the episode."""
        return session.call("zendo_holdout", {}, lambda: {"structures": eng.holdout()})

    @mcp.tool()
    def zendo_submit(labels: list[bool]) -> dict:
        """Submit labels[i] = whether holdout()[i] satisfies the rule.
        Ends the episode and returns the score. Call zendo_holdout first."""
        def run():
            res = dataclasses.asdict(eng.submit(labels))
            session.result_path.write_text(json.dumps(
                {"result": res, "transcript": eng.transcript()}, ensure_ascii=False))
            return res
        return session.call("zendo_submit", {"labels": labels}, run)

    return mcp


def parse_args(argv=None) -> argparse.Namespace:
    env = os.environ.get
    p = argparse.ArgumentParser(description="Zendo MCP server (one episode per process)")
    p.add_argument("--seed", type=int, default=int(env("ZENDO_SEED", "1234")))
    p.add_argument("--tier", type=int, default=int(env("ZENDO_TIER", "2")))
    p.add_argument("--families", default=env("ZENDO_FAMILIES", ""),
                   help="comma-separated subset of 1..9; empty = all")
    p.add_argument("--budget", type=int, default=int(env("ZENDO_BUDGET", "20")))
    p.add_argument("--epsilon", type=float, default=float(env("ZENDO_EPSILON", "0.15")))
    p.add_argument("--holdout-size", type=int, default=int(env("ZENDO_HOLDOUT", "40")))
    p.add_argument("--engine", choices=["real", "fake"], default=env("ZENDO_ENGINE", "real"))
    p.add_argument("--log-dir", default=env("ZENDO_LOG_DIR", "runs/mcp/session"))
    return p.parse_args(argv)


def make_engine(a: argparse.Namespace):
    families = [int(x) for x in a.families.split(",") if x.strip()] or None
    return load(a.engine).Engine.make(seed=a.seed, tier=a.tier, families=families,
                                      budget=a.budget, epsilon=a.epsilon,
                                      holdout_size=a.holdout_size)


def main(argv=None) -> None:
    a = parse_args(argv)
    build_server(Session(make_engine(a), Path(a.log_dir))).run("stdio")


if __name__ == "__main__":
    main()
