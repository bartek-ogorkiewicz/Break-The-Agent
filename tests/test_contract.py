"""Runner acceptance tests (section 8.2), on the fake engine.
Server tests live in tests/test_server.py (they drive the real server over HTTP)."""
import json
import subprocess
import sys
from pathlib import Path

from eval import run_eval

ROOT = Path(__file__).resolve().parents[1]


def _run(out, *extra):
    run_eval.main(["--engine", "fake", "--episodes", "4", "--agent", "all",
                   "--out", str(out), *extra])


def test_runner_is_deterministic_and_survives_errors(tmp_path):
    _run(tmp_path / "a")
    _run(tmp_path / "b")
    for agent in run_eval.BUILTIN:
        a = (tmp_path / "a" / agent / "results.json").read_bytes()
        b = (tmp_path / "b" / agent / "results.json").read_bytes()
        assert a == b, f"{agent} results.json differs between identical runs"
    # mcp runs are not wired yet -> marked as error, runner still writes summary
    mcp = json.loads((tmp_path / "a" / "mcp_1" / "results.json").read_text())
    assert all("error" in e for e in mcp["episodes"])
    assert (tmp_path / "a" / "summary.md").exists()


def test_runner_cli_exit_code(tmp_path):
    p = subprocess.run([sys.executable, "-m", "eval.run_eval", "--engine", "fake",
                        "--episodes", "2", "--out", str(tmp_path)], cwd=ROOT,
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
