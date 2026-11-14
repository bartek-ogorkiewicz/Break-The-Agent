# Break the Agent: Noisy Zendo

An RL environment for Junction × AfterQuery. The agent has to discover a hidden rule over block structures
by asking a **binary oracle that lies with probability ε**. Eliminating hypotheses on its own does not work,
because one lie removes the true rule. To succeed, the agent has to keep a belief over the hypothesis space
and revise it when answers contradict each other.

> Status: skeleton. Server, runner and tests run on the fake engine (`--engine fake`);
> the real engine (`zendo/`) lands from `feat/engine`.

## Install

```bash
git clone https://github.com/bartek-ogorkiewicz/Break-The-Agent.git && cd Break-The-Agent
uv venv -p 3.12 .venv && source .venv/bin/activate
uv pip install -e '.[dev]'
```

## Run the full evaluation (one command)

```bash
python -m eval.run_eval --episodes 20 --seed 1234 --tier 2 --families 1,4,6,7 \
    --budget 20 --epsilon 0.15 --agent all --out runs/ && cat runs/summary.md
```

`--agent all` runs the reference (`bayes`), `greedy`, `random`, `do_nothing`, `stop_early` and three
independent MCP agent runs.

## Environment

- **Observation / space:** _TODO (from `spec.grammar_text`)_
- **Actions (MCP tools):** `zendo_start`, `zendo_probe(structure)`, `zendo_holdout`, `zendo_submit(labels)`
- **Reward:** _TODO (from `zendo/reward.py`)_

## Results

_TODO: table + seed._

## Tests

```bash
pytest                                              # contract, server, runner determinism
ZENDO_TEST_ENGINE=fake pytest tests/test_reward_attacks.py   # attacks against the fake
```

## Known limitations

- An agent with access to an interpreter can enumerate the hypothesis space. _TODO: expand._
