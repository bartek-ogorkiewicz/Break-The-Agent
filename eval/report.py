"""runs/summary.md: one table, agent x (median reward, IQR, probes, accuracy)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _f(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"


def _iqr(g):
    if g.get("reward_p25") is None:
        return "-"
    return f"{g['reward_p25']:.2f}-{g['reward_p75']:.2f}"


def summary_md(results: dict[str, dict], cfg: dict) -> str:
    lines = [
        "# Zendo evaluation summary",
        "",
        "Config: " + ", ".join(f"`{k}={v}`" for k, v in cfg.items()),
        "",
        "| agent | n ok / n | reward median | IQR (p25-p75) | reward mean | probes mean | accuracy mean |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, res in results.items():
        g = res["aggregate"]
        lines.append(
            f"| {name} | {g.get('n_ok', 0)} / {g['n']} | {_f(g.get('reward_median'))} | "
            f"{_iqr(g)} | {_f(g.get('reward_mean'))} | "
            f"{_f(g.get('probes_mean'), 1)} | {_f(g.get('accuracy_mean'))} |")
    return "\n".join(lines) + "\n"


def main(out_dir: str = "runs/") -> None:
    """Rebuild summary.md from existing runs/<agent>/results.json files."""
    out = Path(out_dir)
    results = {p.parent.name: json.loads(p.read_text())
               for p in sorted(out.glob("*/results.json"))}
    if not results:
        sys.exit(f"no results.json under {out}")
    cfg = next(iter(results.values()))["config"]
    (out / "summary.md").write_text(summary_md(results, cfg))
    print((out / "summary.md").read_text())


if __name__ == "__main__":
    main(*sys.argv[1:])
