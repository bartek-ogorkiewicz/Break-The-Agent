# Hidden-rule induction with a noisy oracle

An MCP server named `zendo` is available at `http://zendo-server:8000/mcp`.
It holds one hidden rule over sequences of coloured blocks.

Call the `start` tool first. It returns the structure syntax, the grammar the
hidden rule is drawn from, the probe budget, the noise level, and one example
structure that satisfies the rule.

Your job:

1. Use `probe` to test structures of your own design. Each probe costs one unit
   of budget and returns `true` or `false`.
2. **Every answer is flipped at random with the stated probability.** A single
   answer never rules a hypothesis out for good.
3. Call `holdout` to get the structures you must classify. It is free and does
   not end the episode.
4. Call `submit` with one boolean per holdout structure, in the same order.

Your score rewards accurate labels and penalises spending more probes than an
optimal player would need. Submitting without evidence scores zero; so does
not submitting at all.
