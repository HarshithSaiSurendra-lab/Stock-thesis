# Learning note: Harness Engineering — anatomy of coding agents (v1)

**Status: LEARNING MATERIAL ONLY — NOT a build instruction, NOT registered, NOT run. No ATS code changes.** Keep for when harness-design questions come up.

**Source:** @0xsojalsec post (Nov 17, 2026) pointing to "Harness Engineering: Anatomy, Architecture, and Evolution of Coding Agents" (Barbaste, Darrigol, Vu, Wiltberger; Inclusive Brains / Wavestone AI Lab; July 2026; arXiv:2609.00006, 83 pp, free, CC BY). Triaged in the main chat and exported to the ATS chat Dec 1, 2026.

## Core idea

An agent is a model **plus a harness** — the runtime that couples an LLM to the world through a loop, tools, context management, safety controls, orchestration, and extension surfaces. The paper is a source-code anatomy of eleven production coding harnesses (Claude Code, Codex CLI, Gemini CLI, Mistral Vibe, OpenHands, Aider, Mini-SWE-Agent, Hermes, Pi, OpenCode, OpenClaw) plus Omnigent, the first meta-harness.

## Findings that matter here

- Across ~4M lines of code, **no agent runtime imports a general-purpose agentic framework (0/11)** and **none retrieves code with vector embeddings (0/11)** — the field runs on hand-rolled async loops and deterministic retrieval.
- **Skills lead MCP in adoption (9/11 vs 8/11)**, which validates the skills-first approach already in use here. ACP ships in 6 systems.
- The longitudinal sample (same harnesses source-diffed April → July 2026) shows convergence becoming imitation, and behavioural policy migrating from prompt prose to configuration.
- Thesis: in H1 2026 the coding harness turned from tool to platform.
- The paper closes with 18 design recommendations and a **90-line minimum-viable-harness scaffold**.

## Relevance to ATS

The seven subsystems map onto ATS's own architecture:

- The daily runner is the **loop**.
- The Guardian is a **safety control**.
- The order lifecycle (exact-once, intent store, reconciliation) is **orchestration**.

The paper's "loop and graph engineering come next" line matches the Agents → Loops → Graphs pattern from the agent-building videos already in the ML plan (Cherny/Wu on agent loops — entry 5 in the ML plan's agent-building videos file, exported to ATS Nov 26, 2026).

## What this is not

- **Not a build.** The 90-line scaffold is a candidate proving project for the agent-building stage in the main chat — it is **NOT started and needs his go-ahead**. Do not build it here.
- Not a change to ATS. Nothing in this note alters the runner, the Guardian, the order lifecycle, or any registered experiment. It is reference material for harness-design questions.

Filed Dec 1, 2026. Uncommitted working-tree note, same as the other hypothesis/learning notes.
