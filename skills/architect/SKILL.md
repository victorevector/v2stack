---
name: architect
description: Design a new or changed module boundary before implementation. Use when a change introduces an interface between modules or moves responsibility across them.
---

# Architect

1. Identify the behavior the boundary must support. Read affected callers and modules to find existing contracts and constraints. For a new system, start with the first concrete use case and its constraints.
2. Sketch how a caller would use the feature. Derive the public interface, which module owns each responsibility, and what data crosses the boundary.
3. Compare two plausible boundary shapes against the same use case. Prefer the interface that makes callers know less about the implementation. Record the chosen boundary and the tradeoff that decided it in the conversation or implementing PR (or a clearly dated architecture decision note if the repo keeps an ADR log). If an existing constraint settles the choice, name it. Do not leave point-in-time design notes pretending to specify current user behavior—durable user-facing behavior belongs in automated tests and the project's verification feature map.

Use the sketch to guide implementation when the user requests code. If they ask to review the design first, stop after presenting the sketch. Revisit the design if implementation exposes a constraint the sketch missed.
