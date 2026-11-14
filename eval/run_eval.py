"""Evaluation runner (instructions, section 8).

    python -m eval.run_eval --episodes 20 --seed 1234 --tier 2 --families 1,4,6,7 \
        --budget 20 --epsilon 0.15 --agent all --out runs/

Writes runs/<agent>/results.json for every agent and runs/summary.md.
Built-in players are deterministic: same args -> byte-identical results.json.
A failing episode is recorded with "error" and never aborts the run (exit code 0).
"""
from __future__ import annotations

import argparse
import json
import traceback
from dataclasses import asdict
from pathlib import Path

import numpy as np

from eval import report
from eval.backend import load

BUILTIN = ["bayes", "greedy", "random", "do_nothing", "stop_early"]
MCP_RUNS = 3


def episode_seeds(base: int, n: int) -> list[int]:
    return [base + i for i in range(n)]


def make_engine(backend, cfg: dict, seed: int):
    return backend.Engine.make(seed=seed, tier=cfg["tier"], families=cfg["families"],
                               budget=cfg["budget"], epsilon=cfg["epsilon"],
                               holdout_size=cfg["holdout_size"])


def run_builtin(backend, name: str, cfg: dict, seed: int) -> dict:
    engine = make_engine(backend, cfg, seed)
    res = backend.players[name](engine)
    return {"episode_id": engine.spec.episode_id, "seed": seed, **asdict(res),
            "transcript": engine.transcript()}


def run_mcp(backend, name: str, cfg: dict, seed: int) -> dict:
    # TODO(task 3, after harbor-notes): launch one Harbor trial per episode against
    # server/mcp_server.py and read <log-dir>/result.json back.
    raise NotImplementedError("MCP agent runs via Harbor are not wired up yet")


def run_agent(backend, name: str, cfg: dict) -> dict:
    episodes = []
    for seed in episode_seeds(cfg["seed"], cfg["episodes"]):
        try:
            fn = run_mcp if name.startswith("mcp") else run_builtin
            episodes.append(fn(backend, name, cfg, seed))
        except Exception as e:
            episodes.append({"episode_id": None, "seed": seed, "error": f"{type(e).__name__}: {e}",
                             "traceback": traceback.format_exc(limit=3)})
    return {"config": cfg, "agent": name, "episodes": episodes,
            "aggregate": aggregate(episodes)}


def aggregate(episodes: list[dict]) -> dict:
    ok = [e for e in episodes if "error" not in e]
    out = {"n": len(episodes), "n_ok": len(ok), "n_error": len(episodes) - len(ok)}
    if not ok:
        return out
    r = np.array([e["reward"] for e in ok], dtype=float)
    out.update({
        "reward_mean": round(float(r.mean()), 6),
        "reward_median": round(float(np.median(r)), 6),
        "reward_p25": round(float(np.percentile(r, 25)), 6),
        "reward_p75": round(float(np.percentile(r, 75)), 6),
        "probes_mean": round(float(np.mean([e["probes_used"] for e in ok])), 6),
        "accuracy_mean": round(float(np.mean([e["accuracy"] for e in ok])), 6),
        "submitted_rate": round(sum(bool(e["submitted"]) for e in ok) / len(ok), 6),
    })
    return out


def agents_for(choice: str) -> list[str]:
    if choice == "all":
        return BUILTIN + [f"mcp_{i}" for i in range(1, MCP_RUNS + 1)]
    return [choice]


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Zendo evaluation runner")
    p.add_argument("--episodes", type=int, default=20)
    p.add_argument("--seed", type=int, default=1234)
    p.add_argument("--tier", type=int, default=2)
    p.add_argument("--families", default="1,4,6,7", help="comma-separated, empty = all")
    p.add_argument("--budget", type=int, default=20)
    p.add_argument("--epsilon", type=float, default=0.15)
    p.add_argument("--holdout-size", type=int, default=40)
    p.add_argument("--agent", default="all", choices=BUILTIN + ["mcp", "all"])
    p.add_argument("--engine", default="real", choices=["real", "fake"])
    p.add_argument("--out", default="runs/")
    return p.parse_args(argv)


def main(argv=None) -> int:
    a = parse_args(argv)
    families = sorted(int(x) for x in a.families.split(",") if x.strip()) or None
    # `out` is deliberately left out of config so runs into different dirs still diff equal
    cfg = {"episodes": a.episodes, "seed": a.seed, "tier": a.tier, "families": families,
           "budget": a.budget, "epsilon": a.epsilon, "holdout_size": a.holdout_size,
           "engine": a.engine}
    out = Path(a.out)
    backend = load(a.engine)
    results = {}
    for name in agents_for(a.agent):
        res = run_agent(backend, name, cfg)
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "results.json").write_text(
            json.dumps(res, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        results[name] = res
        print(f"{name:12s} {res['aggregate']}")
    (out / "summary.md").write_text(report.summary_md(results, cfg))
    print(f"\nwrote {out / 'summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
