---
name: cbm-impact
description: "Use when the user wants to know what will break if they change something, or needs safety analysis before editing code. Examples: \"Is it safe to change X?\", \"What depends on this?\", \"What will break?\""
metadata:
  internal: true
---

# Blast Radius with codebase-memory-mcp

1. Resolve the symbol with `search_graph`.
2. Trace inbound callers: `secretzero cbm blast-radius --symbol <name>` or `trace_path` with `direction: inbound`.
3. For a working-tree or staged diff, run `detect_changes`.
4. Report direct callers first, then broader dependents. Treat missing edges as incomplete evidence, not proof of isolation.
5. Warn before editing high fan-in or public CLI/API surfaces.

If CBM is unavailable, inspect imports, tests, and call sites in source, and say the graph was not consulted.
