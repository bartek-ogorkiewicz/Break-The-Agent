#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zbiera wyniki kilku przebiegow Harbora w jedna tabele porownawcza.

Uzycie:
    python3 scripts/summarize.py reference=jobs/A nop=jobs/B agent=jobs/C
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path


def load(job_dir: Path) -> list[dict]:
    """Wyciaga nagrody z result.json jednego przebiegu."""
    path = job_dir / "result.json"
    if not path.exists():
        raise SystemExit(f"brak {path}")
    data = json.loads(path.read_text())
    out = []
    for tr in data.get("trial_results", []):
        vr = tr.get("verifier_result") or {}
        rewards = vr.get("rewards") or {}
        if not rewards:
            continue
        out.append({
            "task": tr.get("task_name", "?"),
            "reward": rewards.get("reward"),
            "accuracy": rewards.get("reward_accuracy"),
            "efficiency": rewards.get("reward_efficiency"),
        })
    return out


def stat(vals: list[float | None], fn) -> str:
    clean = [v for v in vals if isinstance(v, (int, float))]
    return f"{fn(clean):.3f}" if clean else "—"


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)

    rows = []
    detail: dict[str, list[dict]] = {}
    for arg in args:
        if "=" not in arg:
            raise SystemExit(f"oczekiwano label=sciezka, dostano {arg!r}")
        label, raw = arg.split("=", 1)
        trials = load(Path(raw))
        detail[label] = trials
        rewards = [t["reward"] for t in trials]
        rows.append((
            label,
            str(len(trials)),
            stat(rewards, statistics.mean),
            stat(rewards, statistics.median),
            stat([t["accuracy"] for t in trials], statistics.mean),
            stat([t["efficiency"] for t in trials], statistics.mean),
        ))

    head = ("run", "episodes", "reward mean", "reward median",
            "accuracy mean", "efficiency mean")
    widths = [max(len(str(r[i])) for r in (list(rows) + [head]))
              for i in range(len(head))]

    def line(cells):
        return "  ".join(str(c).ljust(w) for c, w in zip(cells, widths)).rstrip()

    print()
    print(line(head))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print(line(r))
    print()

    ref = detail.get("reference")
    agent = detail.get("agent")
    if ref and agent:
        rm = statistics.mean([t["reward"] for t in ref
                              if t["reward"] is not None])
        am = statistics.mean([t["reward"] for t in agent
                              if t["reward"] is not None])
        print(f"GAP: reference {rm:.3f} vs agent {am:.3f} = {rm - am:+.3f}")
        print()

    out = Path("eval-summary.json")
    out.write_text(json.dumps(detail, indent=2))
    print(f"pelne wyniki: {out}")


if __name__ == "__main__":
    main()
