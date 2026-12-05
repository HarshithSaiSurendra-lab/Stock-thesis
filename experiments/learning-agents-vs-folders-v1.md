# Learning note — "Agents are a waste of time" (Van Clief reel) and the Anthropic skills argument

Date: 2026-12-05. Source: Instagram reel by Jake Van Clief (@lostandlucky, verified), posted Dec 5, 2026 — https://www.instagram.com/reel/DgjOSQ3oj-4/ — shared by the user in the main chat, triaged to ATS. Learning material only, NOT a build instruction. The repo is inspiration only — do not install, run, or use it; re-implement any idea natively if it ever earns that.

## What the reel says

"Agents are a waste of time. They always have been." Van Clief cites a Business Insider headline (Dec 8, 2025) where Anthropic researchers say the industry should stop building tons of AI agents and focus on something simpler like folder structure, and promotes his public GitHub repo `icm-architect` (design processes into folder structures instead of agents). He references a viral talk by Barry Zhang (Google DeepMind) titled "DON'T BUILD AGENTS" and claims vindication for a position he was mocked for in an earlier video (2.5M views).

## What Anthropic actually said — the nuance matters

The reel's framing ("agents are dead") overstates the source. Verified from the coverage:

- The source is a talk by Anthropic engineers Barry Zhang and Mahesh Murag, "Don't Build Agents, Build Skills Instead" (AI Engineer Code Summit, 2025). The argument: stop building **a new agent for every job**. One general agent plus a library of skills — a skill is a folder with a SKILL.md file, loaded on demand (progressive disclosure: ~100 tokens at startup, the rest costs nothing until read).
- **"Agents are not dead. Skills run inside them."** Claude Code is itself an agent. Anthropic ships more agent features every month. What they stopped is building a specialised agent per job, each with its own prompt, tools, and bugs — when something changes, you fix it in five places. The place where engineering effort moved is up a layer: from rewriting the loop/harness (now a commodity) to versioning the procedural knowledge.
- Anthropic's lineup is now four task-specific agent *harnesses* (Claude Code for software, Cowork for general knowledge work, Design, Science) rather than one general-purpose autonomous agent. Each is a tightly scoped loop with file tools, test execution, and deterministic verification around it.
- The Business Insider headline (Dec 8, 2025) is real. The viral shorthand ("Anthropic killed agents") is clickbait; the engineering claim underneath is narrower and more useful.

## The ICM method (Van Clief & McDermott)

- Paper: "Interpretable Context Methodology: Folder Structure as Agentic Architecture," Jake Van Clief and David McDermott, arXiv:2603.16021, submitted March 17, 2026 (28 pages). Thesis: "replaces framework-level orchestration with filesystem structure." Numbered folders represent stages; plain markdown files carry the prompts and context that tell a single AI agent what role to play at each step; local scripts handle the mechanical work that does not need AI. One agent, reading the right files at the right moment, does the work that would otherwise require a multi-agent framework.
- Five layers: L0 identity (CLAUDE.md / AGENTS.md at the root), L1 router (CONTEXT.md), L2 stage contract (numbered stage folders), L3 references (`_config/`), L4 output (one artifact per stage). Motto: "ORDER IN NAMES · STATE IN FILES."
- Reference implementation: `RinDig/Interpretable-Context-Methodology-ICM-` (MIT) and the companion `icm-architect` skill (721 stars, MIT) that scaffolds a workspace or restructures a folder into one.
- **Honest limit, stated by the paper's own authors (per the Matt Cullerton read): the paper admits it has no controlled evidence that the folder structure works better than one long chat.** The claim is architectural (inspectability, handoff, cost of loading only the tools relevant to the current stage), not measured.
- The "1% of cases" figure in Van Clief's telling is his rhetoric, not a measurement. The principle underneath — the wiring was never the hard part, the context was — is the takeaway.

## Why it matters for ATS — and why it is not a build

This is a direct challenge to the agentic-system premise, so it is worth a read. But the challenge lands differently on ATS than on the industry it targets:

- **ATS is already harness-first in practice.** The system is one general loop (the daily runner) plus versioned, deterministic pieces: registered experiments, frozen holdouts, a frozen January base, a deterministic backtest engine, paper-only execution, and a kill switch. There is no "a new agent for every job" — there is one runner, one ranker, one guardian, and a set of registered designs. That is much closer to the Anthropic skills pattern (one general agent + folders of procedural knowledge) than to the multi-agent sprawl the talk criticises.
- **What ATS does that ICM does not:** the verification discipline. ICM's selling point is inspectability (state is just files, a human can open any folder and see where the system is). ATS has that too (decision logs, receipts, registry, PROGRESS.md), *plus* the parts ICM does not supply: frozen evaluation windows, pre-registered bars, a kill rule, and cost accounting. The folder structure is the scaffolding; the gates are the substance.
- **The open question (review, not build):** is there anywhere in ATS where a multi-step agent interaction is doing work that a folder of procedural knowledge + a deterministic script would do more cheaply and more inspectably? The honest candidates are the subagent-driven builds (adaptive ranker, attribution, the engine correction) — those are one-off research builds, not the live loop, and they were verified by an independent read of the code before anything was logged. The live loop itself is already a single deterministic path. So the reel's critique does not obviously bite the live system, but it is a useful lens for the next time a multi-agent build is proposed: ask first whether a folder + a script would do it.
- **The correlation-overlay work (Dec 4, NVDA/MU) is the same lesson in a different key:** the market is led by data *and* by correlation, and the way to see that is to graph the overlay. ICM's point is that the folder structure is what lets one agent see the right context at the right moment; the NVDA/MU overlay is what lets one reader see the common factor instead of two separate stories. Both are about making the structure visible rather than adding another agent.

## Status

Filed for when the user has time. No build, no experiment, no change to the January runbook. If a future build proposes a new agent, re-read this note first and ask whether a folder + a script would do it.
