"""Entry point: `watt-moodle-mcp` runs the MCP server; `watt-moodle-mcp init` creates the work folder."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import CONFIG_TEMPLATE, ConfigError, default_workdir, load_config
from .workdir import Workdir


def init(workdir: Path) -> int:
    wd = Workdir(workdir)
    wd.ensure()
    cfg = workdir / "config.toml"
    if cfg.exists():
        print(f"Work folder ready: {workdir} (config.toml already exists, left unchanged)")
    else:
        cfg.write_text(CONFIG_TEMPLATE, encoding="utf-8")
        print(f"Work folder created: {workdir}\nNow edit {cfg} and set moodle_url and moodle_token.")
    return 0


def serve(workdir: Path) -> int:
    from .moodle_client import MoodleClient
    from .server import build_server
    from .tools import Tools

    try:
        config = load_config(workdir)
    except ConfigError as e:
        print(f"watt-moodle-mcp: {e}", file=sys.stderr)
        return 2
    client = MoodleClient(config.moodle_url, config.moodle_token)
    build_server(Tools(config, client)).run("stdio")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="watt-moodle-mcp")
    parser.add_argument("command", nargs="?", choices=["serve", "init"], default="serve")
    parser.add_argument("--workdir", type=Path, default=None,
                        help="Work folder (default: $WATT_MOODLE_WORKDIR or ~/watt-moodle)")
    args = parser.parse_args(argv)
    workdir = args.workdir or default_workdir()
    return init(workdir) if args.command == "init" else serve(workdir)


if __name__ == "__main__":
    sys.exit(main())
