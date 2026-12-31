---
name: cbm-guide
description: "Use when the user asks about codebase-memory-mcp itself — available tools, CLI, graph schema, or workflow reference. Examples: \"What CBM tools are available?\", \"How do I index this repo?\""
metadata:
  internal: true
---

# codebase-memory-mcp Guide

Local code intelligence for SecretZero. Upstream project: https://github.com/DeusData/codebase-memory-mcp

## Always Start Here

1. Confirm `codebase-memory-mcp` is on PATH, or use the MCP tools if the server is connected.
2. Index if needed: `secretzero cbm index` or `codebase-memory-mcp cli index_repository --repo-path "$(pwd)"`.
3. Read the project `name` from `codebase-memory-mcp cli list_projects`.
4. Match the task to a skill below.

If CBM is unavailable, say so and continue with source inspection.

## Skills

| Task | Skill |
|------|-------|
| Understand architecture / "How does X work?" | `cbm-exploring` |
| Blast radius / "What breaks if I change X?" | `cbm-impact` |
| Trace bugs / "Why is X failing?" | `cbm-debugging` |
| Tools, schema, and CLI reference | `cbm-guide` (this file) |

## Tools Reference

| Tool | What it gives you |
|------|-------------------|
| `index_repository` | Build or refresh the graph |
| `list_projects` | Indexed project names |
| `search_graph` | Structural, BM25, and semantic symbol search |
| `trace_path` | Callers, callees, data flow, blast radius |
| `detect_changes` | Git diff mapped to affected symbols |
| `query_graph` | Read-only Cypher-like queries |
| `get_code_snippet` | Source for a qualified name |
| `get_file_outline` | Declarations in one file |
| `get_architecture` | Languages, packages, routes, hotspots |
| `search_code` | Indexed text search |

SecretZero overlay metadata lives in `.secretzero/secrets_overlay.json` when discover or an explicit overlay write has created that sidecar. CBM does not ingest that file.
