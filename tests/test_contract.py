"""Server and runner acceptance tests (sections 7.2 and 8.2), run on the fake engine."""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from eval import run_eval
from server.mcp_server import Session, build_server, make_engine, parse_args

ROOT = Path(__file__).resolve().parents[1]


def _server(tmp_path, *extra):
    a = parse_args(["--engine", "fake", "--budget", "3", "--log-dir", str(tmp_path), *extra])
    return build_server(Session(make_engine(a), tmp_path))


def _call(mcp, name, args=None):
    out = asyncio.run(mcp.call_tool(name, args or {}))
    content = out[0] if isinstance(out, tuple) else out  # return shape differs across mcp 1.x
    return json.loads(content[0].text)


def test_bad_inputs_give_readable_errors_and_server_survives(tmp_path):
    mcp = _server(tmp_path)
    with pytest.raises(ToolError, match="InvalidStructure"):
        _call(mcp, "zendo_probe", {"structure": "XX9"})
    for _ in range(3):
        _call(mcp, "zendo_probe", {"structure": "RT1 RS2"})
    with pytest.raises(ToolError, match="BudgetExhausted"):
        _call(mcp, "zendo_probe", {"structure": "RT1"})
    with pytest.raises(ToolError, match="HoldoutNotRequested"):
        _call(mcp, "zendo_submit", {"labels": [False] * 40})
    hold = _call(mcp, "zendo_holdout")["structures"]
    with pytest.raises(ToolError, match="LabelCountMismatch"):
        _call(mcp, "zendo_submit", {"labels": [False]})
    res = _call(mcp, "zendo_submit", {"labels": [False] * len(hold)})
    assert res["submitted"] is True
    with pytest.raises(ToolError, match="EpisodeClosed"):
        _call(mcp, "zendo_submit", {"labels": [False] * len(hold)})
    # still alive and idempotent
    assert _call(mcp, "zendo_start")["episode_id"] == "fake-1234"
    calls = [json.loads(l) for l in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert [c["ok"] for c in calls].count(False) == 5
    assert (tmp_path / "result.json").exists()


def test_probe_output_shape(tmp_path):
    out = _call(_server(tmp_path), "zendo_probe", {"structure": "RT1 RS2"})
    assert set(out) == {"answer", "probes_left"}
    assert out["answer"] in ("TAK", "NIE") and out["probes_left"] == 2


def test_full_episode_over_stdio(tmp_path):
    """A real MCP client drives the server process end-to-end, no human in the loop."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def run():
        params = StdioServerParameters(
            command=sys.executable, cwd=str(ROOT),
            args=["-m", "server.mcp_server", "--engine", "fake", "--log-dir", str(tmp_path)])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            names = {t.name for t in (await s.list_tools()).tools}
            assert names == {"zendo_start", "zendo_probe", "zendo_holdout", "zendo_submit"}
            await s.call_tool("zendo_start", {})
            for i in range(12):
                await s.call_tool("zendo_probe", {"structure": "RT1 RS2" if i % 2 else "GC3"})
            bad = await s.call_tool("zendo_probe", {"structure": "nonsense"})
            assert bad.isError
            hold = json.loads((await s.call_tool("zendo_holdout", {})).content[0].text)
            res = await s.call_tool("zendo_submit",
                                    {"labels": [False] * len(hold["structures"])})
            assert not res.isError
            return json.loads(res.content[0].text)

    assert 0.0 <= asyncio.run(run())["reward"] <= 1.0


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
