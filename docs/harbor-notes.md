# Harbor notes (task 0)

Source: the `harbor` package, version 0.26.0, read directly from the wheel (`harbor/models/task/config.py`,
`harbor/agents/installed/opencode.py`, `harbor/models/trial/paths.py`). **Still to check against the
AfterQuery starter kit and scoring skeleton when we get them.**

## How a task plugs in

A Harbor task is a directory:

```
task/
  task.toml            # config: [agent], [verifier], [environment] incl. mcp_servers
  instruction.md       # the prompt the agent receives
  environment/Dockerfile
  tests/test.sh        # verifier; MUST write the reward
  solution/solve.sh    # optional reference solution (oracle agent)
```

### MCP server declaration (`[environment] mcp_servers`, `MCPServerConfig`)

```toml
[[environment.mcp_servers]]
name = "zendo"
transport = "stdio"            # "stdio" | "sse" | "streamable-http" ("http" is an alias)
command = "python"
args = ["-m", "server.mcp_server", "--seed", "1234", "--engine", "real"]
# for sse / streamable-http use: url = "http://zendo:8000/mcp"
```

- `stdio` needs `command`; `sse`/`streamable-http` need `url`. Headers are HTTP-only and must reference
  credentials as `${VAR}`.
- OpenCode turns these into `~/.config/opencode/opencode.json` →
  `{"mcp": {"zendo": {"type": "local", "command": [...]}}}` (stdio) or `{"type": "remote", "url": ...}`.
- With **stdio** the server runs **inside the agent's container**, as a child of OpenCode.

### Reward / result format

- The verifier writes `/logs/verifier/reward.txt` (one float) **or** `/logs/verifier/reward.json`.
- So `tests/test.sh` has to turn our `result.json` (written by `zendo_submit`) into `reward.txt`.
  If `result.json` is missing (agent never submitted) → reward `0`.

## Our tool signatures (section 7, unchanged)

| tool | input | output |
|---|---|---|
| `zendo_start` | – | every `EpisodeSpec` field as JSON |
| `zendo_probe` | `structure: str` | `{"answer": "TAK"\|"NIE", "probes_left": int}` |
| `zendo_holdout` | – | `{"structures": [str, ...]}` |
| `zendo_submit` | `labels: list[bool]` | every `EpisodeResult` field as JSON |

## Risks → for Kuba

1. **The agent has a shell.** OpenCode ships with bash/file tools, and with stdio the engine source
   (`zendo/`) plus the CLI `--seed` are in the same container. The agent could then just read the rule
   (`ps aux`, `cat zendo/...`, or `ZendoEngine.make(seed)`), which is a full reward hack.
   Fix: run the MCP server as a **separate compose service** over `streamable-http`, so the agent's
   container has neither the engine code nor the seed. Harbor has compose support
   (`environments/*/compose.py`); this still needs checking.
2. **The agent can write files.** If `result.json` / `reward.txt` sit where the agent can write, it can forge
   the reward. Fix: keep them in the server's container, or have the verifier **replay** `calls.jsonl`
   through a fresh `make(seed)` (determinism, section 4.4, makes this possible) and recompute the reward.
3. `"TAK"/"NIE"` is Polish in an otherwise English interface. This is fine as long as `grammar_text`
   explains it, but it is a possible "trick wording" deduction. Worth considering `"YES"/"NO"`, which is a
   contract change, so it needs Kuba.
4. Package dependency: `mcp` 2.x renamed FastMCP → pinned `mcp>=1.2,<2`.

## Question for the mentors (Daksh / Ved), not yet asked

> Is the agent's tool configuration (shell, Python) supplied by the team in the repo, or is it fixed on the
> judges' side?

Answer: _TODO_
