# Zendo under a noisy oracle

A hidden-rule induction environment where **every answer is a lie with
probability ε**. Hard elimination stops working; the agent has to carry a
belief distribution and revise it when evidence contradicts what it already
concluded.

Built for AfterQuery's *Break the Agent* challenge. Runs on Harbor 0.26 over
MCP.

## Quick start

```bash
harbor run --path dataset/ --agent oracle    # reference run, 20 episodes
```

No model credits needed: the reference policy is algorithmic. Reproduce the
baselines the same way:

```bash
harbor run --path dataset/ --agent nop       # do-nothing baseline
harbor run --path dataset/ --agent <agent> --model <model>   # frontier agent
```

Regenerate the dataset (one task directory per episode, seeds 1001–1020):

```bash
python3 scripts/make_dataset.py --episodes 20 --out dataset/
```

## The environment

**Structures.** A sequence of 1–6 blocks, each written as three characters:
colour `R|G|B`, shape `T|S|C`, size `1|2|3`. For example `RT2 GS1 BC3`.
About 4·10⁸ structures exist.

**The hidden rule** is one atom, or two atoms combined with `AND` (tier 2) or
with `AND`/`OR`/`AND NOT` (tier 3). Atoms are drawn from nine published
families: length, count, diversity, position, extremum, adjacency,
monotonicity, arithmetic, implication. The agent is told which families are
in play — without that the hypothesis space is unbounded and the task
measures luck rather than experiment design.

**Actions** (MCP tools): `start`, `probe(structure)`, `holdout()`,
`submit(labels)`.

**Noise.** Each `probe` answer is flipped with probability ε = 0.15. This is
stated in the task description the agent receives.

**Reward.**

```
m       = 2 · 0.5/√K                        chance margin, K = holdout size
skill   = max(0, (accuracy − 0.5 − m) / (0.5 − m))
eff     = min(1, ceiling_probes / max(probes_used, ceiling_probes))
reward  = skill · eff
```

`ceiling_probes = ⌈log₂|H| / (1 − H₂(ε))⌉` — the information-theoretic
minimum number of probes, corrected for channel capacity. At ε = 0.15 one
answer carries 0.39 bits, not 1.0.

The holdout is **balanced 50/50** and biased toward near-miss structures that
separate the true rule from its closest competitors, so label accuracy
approximates semantic equivalence rather than curve-fitting.

## Results

Default configuration: tier 2, families 1/4/6/7, ε = 0.15, budget 40,
holdout 120. Dataset: 20 episodes, seeds 1001–1020.

### Through Harbor

| Run | Reward | Accuracy | Exceptions |
|---|---|---|---|
| `oracle` — reference (Bayesian) | **0.937** | **1.000** | 0 |
| `nop` — do-nothing baseline | 0.000 | — | 0 |
| frontier agent | _pending_ | _pending_ | |

The reference identified the rule correctly in all 20 episodes. Its reward
spread (0.51–1.00) comes entirely from probe count, not from mistakes. Note
that it does **not** score a flat 1.0: on most episodes it spends one or two
probes above the information floor, and the reward reflects that.

### Where the difficulty comes from

Measured in-process over 20 episodes per noise level, comparing the Bayesian
reference against an otherwise identical player that treats each answer as
certain (hard elimination):

| ε | ceiling | Bayesian | Hard elimination | gap |
|---|---|---|---|---|
| 0.00 | 8 | 1.000 | 1.000 | 0.000 |
| 0.05 | 11 | 1.000 | 1.000 | 0.000 |
| 0.10 | 15 | 1.000 | 0.806 | +0.194 |
| 0.15 | 20 | 1.000 | 0.337 | +0.663 |
| 0.20 | 28 | 1.000 | 0.154 | +0.846 |

**At ε = 0 the two players are indistinguishable.** The gap is produced by
belief revision and by nothing else — not by the search space, not by the
budget, not by the reward shape.

## Reward integrity

Maximum reward over 20 episodes for each strategy that avoids doing the task:

| Attack | Max reward |
|---|---|
| do nothing | 0.000 |
| label everything `false` | 0.000 |
| label everything `true` | 0.000 |
| one probe, then random labels | 0.001 |
| exhaust the budget on one structure, then guess | 0.000 |

Three design decisions hold this up:

1. **Balanced holdout.** Any rule-independent strategy sits at 0.5 accuracy.
2. **Chance margin.** Reward pays only for accuracy beyond two standard
   errors of guessing, so a lucky run of coin flips earns nothing.
3. **One source of truth.** The reward is computed by the engine instance
   that actually played the episode and read by the verifier over HTTP. The
   verifier overwrites `reward.json` on every path, so an agent writing its
   own reward file changes nothing.

### Why the engine is in a separate container

The agent has a shell. If the MCP server ran over stdio in the agent's
container, the agent could read the engine source and the episode seed and
reconstruct the rule without probing. The engine, the hidden rule, the seed
and the holdout labels live only in the `zendo-server` container. `start()`
returns a whitelist that excludes the seed, and `episode_id` is hashed so it
does not carry the seed either.

`/verify`, `/reference` and `/transcript` require a token held in the compose
file and in `[verifier.env]` / `[solution.env]`, neither of which is visible
from the agent's container. Missing token means refuse, not allow.

## Reproducibility

Everything derives from one seed per episode. The noise RNG is a separate
stream consumed exactly once per `probe()`, in call order, so re-running a
seed reproduces the rule, the seed example, the holdout, the lies and the
reward bit for bit.

The reference policy runs server-side because it needs the enumerated
hypothesis space — which is precisely what the agent must not have. That is
why it is reachable through Harbor's `oracle` agent rather than as a script
the judges run alongside.

## Known limitations

- **Requires the `docker` environment provider.** This is a multi-container
  task; Harbor does not support those on Daytona, Modal or E2B.
- **An agent that writes code can close the gap.** The rule grammar is
  published, so a sufficiently determined agent could enumerate the
  hypothesis space and implement Bayesian filtering itself. We consider that
  a correct solution, not an exploit — the task is hard because the agent has
  to decide that elimination is not enough, and that decision is the thing we
  measure. We did not remove tools to manufacture a gap.
- **Stop-early is covered by two paths.** Through Harbor, `nop` covers
  terminating without submitting (reward 0). The more adversarial variant —
  fetch the holdout and submit immediately — is covered by the in-process
  attack suite (reward 0.000).
- The environment is **training-ready but untrained**: the Bayesian reference
  generates optimal-play trajectories deterministically and without API
  credits, which is a ready supervised dataset. We did not attempt the
  stretch goal.

## Tests and in-process evaluation

```bash
uv venv -p 3.12 .venv && source .venv/bin/activate && uv pip install -e '.[dev]'
pytest                       # server over MCP/HTTP, runner determinism, reward attacks
python -m eval.run_eval --episodes 20 --seed 1001 --budget 40 --holdout-size 120 \
    --agent all --out runs/ && cat runs/summary.md
```

- `tests/test_server.py` drives the real `server.py` over MCP/HTTP: readable errors, the server
  survives bad input, `/verify` `/reference` `/transcript` return 401 without a valid token, an empty
  server token fails closed, `/verify` returns exactly what `submit` returned, and replaying the
  transcript on a fresh engine reproduces the served result.
- `tests/test_reward_attacks.py` runs every attack from the table above against the engine, plus
  perfect play (1.0), correct-but-wasteful play (about 0.5) and seed-leak checks.
- `eval.run_eval` plays all built-in players in-process. Two runs with the same seed produce
  byte-identical `results.json` files.

## Layout

```
task.toml                        Harbor task definition, MCP server declared
instruction.md                   what the agent is told
environment/
  Dockerfile                     agent container
  docker-compose.yaml            adds the zendo-server service
  zendo-server/                  engine + MCP server (agent cannot read this)
tests/test.sh                    verifier: reads /verify, writes reward.json
solution/solve.sh                reference run, invoked by the oracle agent
scripts/make_dataset.py          generates N task directories
```
