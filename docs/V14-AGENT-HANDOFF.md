# V14 agent handoff

Use existing F06 roles quant-researcher or strategy-optimizer for Claude Code or Codex. Apply the same F09 approved isolation and read-only workflow. The only required input is the JSON emitted by market_v14 agent-packet. Do not give the model the full report, repository history or raw archive; those contain exposed forward outcomes. No tool access is required for this proposal task.

Prompt: "Read this synthetic development-only packet. Propose one policy inside its fixed grid and explain the development evidence and uncertainty. Return JSON with exactly schema, plan_id, policy, rationale. No order, approval, promotion, new code, risk/cost changes or requests for future observations."

The operator reviews the output using market_v14 review-proposal, then independently decides whether to design a new preregistered experiment on new development data. This does not start a run. Actual Claude/Codex sessions and sandbox verification remain external acceptance items. Never share market data with a model without rights.
