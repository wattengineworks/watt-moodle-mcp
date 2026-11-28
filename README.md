# watt-moodle-mcp

An open-source [MCP](https://modelcontextprotocol.io) server that lets an AI model, including a **local** model in LM Studio, do Moodle admin work **safely**. It grows one admin workflow per episode of the Watt Engineworks YouTube series.

**Episode 1:** turn an SIS export CSV into verified, hidden course shells, organized in term and department categories.

## Safety by design

- **Plan, then do, then verify.** Nothing is created until a validated plan exists. Every run can be previewed with `dry_run`, and the result is verified by re-reading Moodle.
- **Hard allowlist.** The server can call only the Moodle functions listed in `moodle_client.py`. It has no delete function and no "call anything" tool.
- **The model never touches your data.** CSVs are read by the server from an inbox folder, not retyped by the model.
- **Audit log.** Every Moodle write is logged in `logs/audit.jsonl`. The token is never logged.

## Install

Needs [uv](https://docs.astral.sh/uv/). Create your work folder (Windows example):

