---
name: cbm-exploring
description: "Use when the user asks how code works, wants to understand architecture, trace execution flows, or explore unfamiliar parts of the codebase. Examples: \"How does X work?\", \"What calls this function?\", \"Show me the auth flow\""
metadata:
  internal: true
---

# Exploring SecretZero with codebase-memory-mcp

1. Index if the graph is missing or stale: `secretzero cbm index`.
2. Start with `get_architecture` for languages, packages, routes, and hotspots.
3. Find symbols with `search_graph` (`name_pattern`, `query`, or `semantic_query`).
4. Follow callers and callees with `trace_path`.
5. Read the implementation with `get_code_snippet` or `get_file_outline`.
6. Confirm graph results against source before changing behavior.

If CBM is unavailable, use repository search and file reads, and say the graph was not consulted.
