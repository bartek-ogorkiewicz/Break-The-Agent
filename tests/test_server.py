"""Acceptance tests for the real MCP server (environment/zendo-server/server.py),
driven over HTTP exactly like Harbor's agent and verifier do.

Section 7.2 (bad inputs give readable errors, server survives), the verifier
endpoints and their token, and the determinism proof (replaying the transcript
on a fresh engine reproduces the served result).
"""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER_DIR = Path(os.environ.get("ZENDO_SERVER_DIR", ROOT / "environment" / "zendo-server"))
if not (SERVER_DIR / "server.py").exists():
    pytest.skip(f"no server.py in {SERVER_DIR}", allow_module_level=True)
fastmcp = pytest.importorskip("fastmcp")

TOKEN = "test-token-123"
ENV = {"ZENDO_SEED": "1013", "ZENDO_TIER": "2", "ZENDO_FAMILIES": "1,4,6,7",
       "ZENDO_BUDGET": "40", "ZENDO_EPSILON": "0.15", "ZENDO_HOLDOUT": "120"}


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, tmp_path, token=TOKEN, **env):
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.result_path = tmp_path / "result.json"
        e = {**os.environ, **ENV, **env, "ZENDO_VERIFY_TOKEN": token,
             "ZENDO_RESULT_PATH": str(self.result_path)}
        self.proc = subprocess.Popen(
            [sys.executable, str(ROOT / "tests" / "_launch_server.py"),
             str(SERVER_DIR), str(self.port)],
            env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        for _ in range(150):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                return
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError(self.proc.stderr.read())
                time.sleep(0.1)
        raise RuntimeError("server did not come up")

    def stop(self):
        self.proc.terminate()
        self.proc.wait(5)

    def http(self, method, path, token=None):
        req = urllib.request.Request(self.url + path, method=method)
        if token is not None:
            req.add_header("x-zendo-verify", token)
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def tools(self, calls):
        """Run [(tool, args), ...] in one MCP session; return the list of outputs."""
        async def run():
            out = []
            async with fastmcp.Client(self.url + "/mcp") as c:
                for name, args in calls:
                    r = await c.call_tool(name, args, raise_on_error=False)
                    out.append(json.loads(r.content[0].text) if r.content else None)
            return out
        return asyncio.run(run())

    def list_tools(self):
        async def run():
            async with fastmcp.Client(self.url + "/mcp") as c:
                return {t.name for t in await c.list_tools()}
        return asyncio.run(run())


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path)
    yield s
    s.stop()


def test_tools_and_start_hide_the_seed(srv):
    assert srv.list_tools() == {"start", "probe", "holdout", "submit"}
    (spec,) = srv.tools([("start", {})])
    assert "seed" not in spec
    leaked = {k: v for k, v in spec.items() if ENV["ZENDO_SEED"] in str(v)}
    assert not leaked, f"seed visible to the agent in {leaked}"


def test_bad_inputs_give_readable_errors_and_server_survives(srv):
    out = srv.tools([
        ("probe", {"structure": "XX9"}),
        ("probe", {"structure": "RT1 RT1 RT1 RT1 RT1 RT1 RT1"}),
        ("submit", {"labels": [True] * 120}),          # before holdout
        ("holdout", {}),
        ("submit", {"labels": [True]}),                # wrong count
    ])
    assert out[0]["error"] == "InvalidStructure" and out[0]["message"]
    assert out[1]["error"] == "InvalidStructure"
    assert out[2]["error"] == "HoldoutNotRequested"
    assert len(out[3]["structures"]) == 120
    assert out[4]["error"] == "LabelCountMismatch"

    spent = srv.tools([("probe", {"structure": "RT1"})] * 40)
    assert spent[-1]["probes_left"] == 0
    (over,) = srv.tools([("probe", {"structure": "RT1"})])
    assert over["error"] == "BudgetExhausted"

    hold = srv.tools([("holdout", {})])[0]["structures"]
    first, second = srv.tools([("submit", {"labels": [False] * len(hold)}),
                               ("submit", {"labels": [False] * len(hold)})])
    assert first["submitted"] is True
    assert second["error"] == "EpisodeClosed"
    (spec,) = srv.tools([("start", {})])         # still alive after everything
    assert spec["budget"] == 40


@pytest.mark.parametrize("method,path", [("GET", "/verify"), ("POST", "/reference"),
                                         ("GET", "/transcript")])
@pytest.mark.parametrize("token", [None, "", "wrong-token"])
def test_verifier_endpoints_reject_without_valid_token(srv, method, path, token):
    """/reference without a token would let the agent ask the oracle to solve the task."""
    status, _ = srv.http(method, path, token)
    assert status == 401
    # ...and the rejected call did not touch the episode
    assert srv.tools([("probe", {"structure": "RT1"})])[0]["probes_left"] == 39


def test_empty_server_token_fails_closed(tmp_path):
    """A server started with no ZENDO_VERIFY_TOKEN must refuse everything, not allow it."""
    s = Server(tmp_path, token="")
    try:
        for method, path in [("GET", "/verify"), ("POST", "/reference"), ("GET", "/transcript")]:
            for tok in (None, ""):
                assert s.http(method, path, tok)[0] == 401, (method, path, tok)
    finally:
        s.stop()


def test_transcript_closed_until_episode_ends(srv):
    assert srv.http("GET", "/transcript", TOKEN)[0] == 409


def test_do_nothing_verifies_to_zero(srv):
    status, res = srv.http("GET", "/verify", TOKEN)
    assert status == 200 and res["reward"] == 0.0 and res["submitted"] is False


def test_verify_returns_exactly_what_submit_returned(srv):
    calls = [("probe", {"structure": s}) for s in ["RT1", "GS2 BC3", "RT1 RT2", "BC1"] * 3]
    srv.tools(calls)
    hold = srv.tools([("holdout", {})])[0]["structures"]
    (served,) = srv.tools([("submit", {"labels": [i % 2 == 0 for i in range(len(hold))]})])
    status, verified = srv.http("GET", "/verify", TOKEN)
    assert status == 200
    assert verified == served
    assert json.loads(srv.result_path.read_text()) == served


def test_reference_run_beats_threshold(srv):
    status, res = srv.http("POST", "/reference", TOKEN)
    assert status == 200 and res["reward"] > 0.70
    assert srv.http("GET", "/verify", TOKEN)[1]["reward"] == res["reward"]
    assert srv.http("POST", "/reference", TOKEN)[0] == 409   # cannot replay a closed episode


def test_replaying_transcript_reproduces_served_result(srv):
    """Determinism proof (section 4.4). Diagnostic only: the verifier never recomputes
    the reward, /verify stays the single source of truth."""
    structs = ["RT1", "GS2 BC3", "RT1 RT2 RT3", "BC1 GS1", "RS3", "GT2 GT2"] * 4
    probes = srv.tools([("probe", {"structure": s}) for s in structs])
    hold = srv.tools([("holdout", {})])[0]["structures"]
    labels = [i % 3 == 0 for i in range(len(hold))]
    (served,) = srv.tools([("submit", {"labels": labels})])
    transcript = srv.http("GET", "/transcript", TOKEN)[1]

    sys.path.insert(0, str(SERVER_DIR))
    try:
        from zendo import ZendoEngine
        fresh = ZendoEngine.make(seed=int(ENV["ZENDO_SEED"]), tier=2, families=[1, 4, 6, 7],
                                 budget=40, epsilon=0.15, holdout_size=120)
        for s, p in zip(structs, probes):
            assert fresh.probe(s).answer == p["answer"], s
        assert fresh.holdout() == hold
        assert fresh.submit(labels).public_dict() == served
        assert fresh.transcript() == transcript
    finally:
        sys.path.remove(str(SERVER_DIR))
