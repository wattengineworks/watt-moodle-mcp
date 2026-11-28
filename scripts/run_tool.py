"""Dev helper: call one watt-moodle-mcp tool directly (no LLM), for end-to-end testing.

Usage (from the project folder):
  uv run python scripts\\run_tool.py <tool> [args...]
Examples:
  uv run python scripts\\run_tool.py get_site_info
  uv run python scripts\\run_tool.py plan_term_shells sis_export_202710.csv
  uv run python scripts\\run_tool.py preview_term_shells <plan_id>
  uv run python scripts\\run_tool.py create_term_shells <plan_id>
Work folder: env WATT_MOODLE_WORKDIR, else the default next to the project.
"""
import os
import sys
from pathlib import Path

from watt_moodle_mcp.config import load_config
from watt_moodle_mcp.moodle_client import MoodleClient
from watt_moodle_mcp.tools import Tools

DEFAULT = Path(r"C:\Users\glenn\Claude\Projects\watt-moodle-mcp-work")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    name, raw = argv[0], argv[1:]
    args = [(a.lower() == "true") if a.lower() in ("true", "false") else a for a in raw]
    config = load_config(Path(os.environ.get("WATT_MOODLE_WORKDIR", DEFAULT)))
    tools = Tools(config, MoodleClient(config.moodle_url, config.moodle_token))
    fn = getattr(tools, name, None)
    if name.startswith("_") or not callable(fn):
        print(f"Unknown tool: {name}")
        return 2
    print(fn(*args))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
