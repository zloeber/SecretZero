---
name: cbm-debugging
description: "Use when the user is debugging a bug, tracing an error, or asking why something fails. Examples: \"Why is X failing?\", \"Where does this error come from?\", \"Trace this bug\""
metadata:
  internal: true
---

# Debugging with codebase-memory-mcp

1. Search for the error text or suspect symbol with `search_code` and `search_graph`.
2. Trace callers and callees with `trace_path`.
3. Read the failing path with `get_code_snippet` and `get_file_outline`.
4. If the bug is a regression, run `detect_changes` on the current diff.
5. Confirm the graph path in source and tests before changing code.

If CBM is unavailable, debug from source, tests, and runtime output, and say the graph was not consulted.
