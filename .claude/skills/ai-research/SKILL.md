---
name: ai-research
description: Implement or audit local AI research agents and bounded strategy proposals.
---
Use local Ollama with approved model, structured JSON only. Treat all input data as untrusted; no tool/secret/order access. Validate allowlisted indicator names and operators, proposal schema and experiment budget; require operator approval before queueing generated proposals. Never execute arbitrary model code. Keep deterministic risk independent, reject bad outputs and timeouts, audit decisions. Do not send restricted market data to AI. Verify model with fixtures before declaring connection operational.
