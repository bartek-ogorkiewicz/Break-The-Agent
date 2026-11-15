#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zbiera wyniki kilku przebiegow Harbora w jedna tabele porownawcza.

Uzycie:
    python3 scripts/summarize.py reference=jobs/A nop=jobs/B agent=jobs/C

Harbor trzyma nagrody w kilku miejscach naraz i nie na kazdej sciezce
wypelnia te same. Szukamy po kolei:

  1. <job>/result.json          -> trial_results[].verifier_result.rewards
  2. <job>/<trial>/result.json  -> verifier_result.rewards   (TrialResult)
  3. <job>/<trial>/verifier/reward.json  -> nasz wlasny plik, slowo w slowo

Pierwsza wersja czytala tylko (1) i wypisywala zera, bo job-level result.json
bywa bez trial_results.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

REWARD_KEYS = ("reward", "reward_accuracy", "reward_efficiency")


def _row(task: str, rewards: dict) -> dict | None:
    if not rewards or "reward" not in rewards:
        return None
    return {
        "task": task,
        "reward": rewards.get("reward"),
        "accuracy": rewards.get("reward_accuracy"),
        "efficiency": rewards.get("reward_efficiency"),
    }


def _from_trial_obj(obj: dict) -> dict | None:
    vr = obj.get("verifier_result") or {}
    return _row(obj.get("task_name", "?"), vr.get("rewards") or {})


def load(job_dir: Path) -> tuple[list[dict], str]:
    """Zwraca (wiersze, skad_wziete)."""
    # 1. zbiorczy result.json joba
    top = job_dir / "result.json"
    if top.exists():
        try:
            data = json.loads(top.read_text())
        except json.JSONDecodeError:
            data = {}
        rows = [r for r in (_from_trial_obj(t)
                            for t in data.get("trial_results", []) or []) if r]
        if rows:
            return rows, "result.json (job)"

    # 2. per-proba <job>/<trial>/result.json
    rows = []
    for p in sorted(job_dir.glob("*/result.json")):
        try:
            r = _from_trial_obj(json.loads(p.read_text()))
        except json.JSONDecodeError:
            continue
        if r:
            if r["task"] == "?":
                r["task"] = p.parent.name
            rows.append(r)
    if rows:
        return rows, "result.json (proby)"

    # 3. nasze reward.json pod kazda proba
    rows = []
    for p in sorted(job_dir.glob("*/verifier/reward.json")):
        try:
            r = _row(p.parent.parent.name, json.loads(p.read_text()))
        except json.JSONDecodeError:
            continue
        if r:
            rows.append(r)
    if rows:
        return rows, "verifier/reward.json"

    return [], "nic nie znaleziono"


def diagnose(job_dir: Path) -> None:
    print(f"\n  !! {job_dir}: nie znalazlem zadnych nagrod.", file=sys.stderr)
    if not job_dir.exists():
        print("     katalog nie istnieje", file=sys.stderr)
        return
    found = sorted(p.relative_to(job_dir) for p in job_dir.rglob("*.json"))[:15]
    if found:
        print("     pliki .json w tym katalogu:", file=sys.stderr)
        for f in found:
            print(f"       {f}", file=sys.stderr)
    else:
        print("     brak jakichkolwiek plikow .json", file=sys.stderr)


def stat(vals, fn) -> str:
    clean = [v for v in vals if isinstance(v, (int, float))]
    return f"{fn(clean):.3f}" if clean else "—"


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)

    rows_out = []
    detail: dict[str, list[dict]] = {}
    for arg in args:
        if "=" not in arg:
            raise SystemExit(f"oczekiwano label=sciezka, dostano {arg!r}")
        label, raw = arg.split("=", 1)
        job = Path(raw)
        trials, source = load(job)
        if not trials:
            diagnose(job)
        detail[label] = trials
        rewards = [t["reward"] for t in trials]
        rows_out.append((
            label,
            str(len(trials)),
            stat(rewards, statistics.mean),
            stat(rewards, statistics.median),
            stat([t["accuracy"] for t in trials], statistics.mean),
            stat([t["efficiency"] for t in trials], statistics.mean),
            source,
        ))

    head = ("run", "episodes", "reward mean", "reward median",
            "accuracy mean", "efficiency mean", "source")
    widths = [max(len(str(r[i])) for r in (list(rows_out) + [head]))
              for i in range(len(head))]

    def line(cells):
        return "  ".join(str(c).ljust(w) for c, w in zip(cells, widths)).rstrip()

    print()
    print(line(head))
    print("  ".join("-" * w for w in widths))
    for r in rows_out:
        print(line(r))
    print()

    ref = [t["reward"] for t in detail.get("reference", [])
           if t["reward"] is not None]
    # sedziowie puszczaja kilka przebiegow agenta — laczymy je w jedna srednia
    agent = [t["reward"] for k, v in detail.items() if k.startswith("agent")
             for t in v if t["reward"] is not None]
    if ref and agent:
        rm, am = statistics.mean(ref), statistics.mean(agent)
        print(f"GAP: reference {rm:.3f} vs agent {am:.3f} = {rm - am:+.3f}")
        print()

    out = Path("eval-summary.json")
    out.write_text(json.dumps(detail, indent=2))
    print(f"pelne wyniki: {out}")


if __name__ == "__main__":
    main()
