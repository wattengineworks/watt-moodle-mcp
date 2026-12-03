# watt-moodle-mcp

An open-source [MCP](https://modelcontextprotocol.io) server that lets an AI model, including a **local** model in LM Studio, do Moodle admin work **safely**. It grows one admin workflow per episode of the Watt Engineworks YouTube series.

**Episode 1:** turn an SIS export CSV into verified, hidden course shells, organized in term and department categories.

## Safety by design

- **Plan, then do, then verify.** Nothing is created until a validated plan exists. Every run can be previewed with the read-only `preview_term_shells`, and the result is verified by re-reading Moodle.
- **Hard allowlist.** The server can call only the Moodle functions listed in `moodle_client.py`. It has no delete function and no "call anything" tool.
- **The model never touches your data.** CSVs are read by the server from an inbox folder, not retyped by the model.
- **Audit log.** Every Moodle write is logged in `logs/audit.jsonl`. The token is never logged.

## IMPORTANT: put a human between the model and Moodle

A preview is not a gate. In testing, a small local model (Qwen 3.5 9B) previewed a plan, decided "no errors, I will now execute", and created 32 courses without asking. The server cannot stop that; only your client can.

So the server has exactly **one tool that writes to Moodle: `create_term_shells`**, and it has no `dry_run` flag. Preview is a separate read-only tool, `preview_term_shells`.

**In LM Studio, set `create_term_shells` to Ask and leave the other six tools on Allow.** (Right-hand Integrations panel, open `mcp/watt-moodle`, then Tools.) Now every approval prompt you ever see means "this will write to Moodle". Read the plan ID, then Proceed or Deny. Do not use "Allow all" with this server.

| Tool | Setting |
|---|---|
| `get_site_info`, `find_course`, `list_inbox`, `plan_term_shells`, `preview_term_shells`, `verify_term_shells` | Allow |
| `create_term_shells` | **Ask** |

## Install

Windows, PowerShell. No Git or Python install needed; uv fetches everything.

1. Set up Moodle first: [docs/moodle-setup.md](docs/moodle-setup.md) (web services, a bot user, a narrow role, a token).
2. Install uv, then close and reopen PowerShell:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

3. Create the work folder (`inbox`, `plans`, `processed`, `failed`, `logs`, `config.toml`) in your user folder:

   ```powershell
   uvx --from https://github.com/wattengineworks/watt-moodle-mcp/archive/refs/tags/v0.1.2-ep1.zip watt-moodle-mcp init
   ```

4. Put your Moodle address and token in the config file, save, close:

   ```powershell
   notepad $HOME\watt-moodle\config.toml
   ```

   Keep this file private. Never paste the token into a chat.
5. In LM Studio, open the right-hand Integrations panel, Install, Edit mcp.json, and add this server:

   ```json
   {
     "mcpServers": {
       "watt-moodle": {
         "command": "uvx",
         "args": ["--from", "https://github.com/wattengineworks/watt-moodle-mcp/archive/refs/tags/v0.1.2-ep1.zip", "watt-moodle-mcp"],
         "timeout": 600000
       }
     }
   }
   ```

6. Restart LM Studio. `mcp/watt-moodle` should list **7 tools**. Set `create_term_shells` to **Ask** and the other six to Allow (table above).
7. Test: in a new chat, ask "Use get_site_info." It should name your Moodle site and the bot user.

`"timeout": 600000` gives each tool call up to 10 minutes. Without it LM Studio cut off planning a 5,000-row file ("request timed out"). In our tests, planning took about 15 seconds for 500 rows, about 1 minute for 2,000, and about 2 minutes for 5,000 (one small VPS).

Each plan also writes two files to `plans\` for you (not the model): `<plan-id>-rejected.csv` (every bad row with its line, CRN and reason, written before anything is created) and `<plan-id>-preview.csv` (every course the run would create). For files over 40 courses the model sees counts per department and the first 10 courses; the full list is in the preview file.

The work folder defaults to `%USERPROFILE%\watt-moodle`. To use another folder, add `"--workdir", "C:\\path\\to\\folder"` to `args` (and to the `init` command).

## Undo

There is no delete tool. To remove what a run created, use Moodle itself: delete the term's category with **Delete all** (the default *moves* the courses instead), or use Site administration > Courses > Upload courses with a CSV of `shortname,delete` rows (`delete` = 1), Upload mode "Only update existing courses" and Allow deletes = Yes. Back up first.
