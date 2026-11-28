import asyncio
import re

from watt_moodle_mcp.__main__ import main
from watt_moodle_mcp.server import build_server
from watt_moodle_mcp.tools import Tools


def test_full_workflow_through_tools(config, moodle, workdir, source):
    t = Tools(config, moodle)
    assert "Fake Moodle" in t.get_site_info()
    assert source.name in t.list_inbox()
    planned = t.plan_term_shells(source.name)
    plan_id = re.search(r"Plan (\S+) for", planned).group(1)
    assert "32 course(s) ready" in planned
    assert "DRY RUN" in t.create_term_shells(plan_id)
    assert "32 course(s) created" in t.create_term_shells(plan_id, dry_run=False)
    assert "VERIFIED: 32 of 32" in t.verify_term_shells(plan_id)
    assert "hidden" in t.find_course("10101.202710")


def test_errors_are_text_not_exceptions(config, moodle):
    t = Tools(config, moodle)
    assert t.plan_term_shells("../config.toml").startswith("ERROR:")
    assert t.create_term_shells("nope").startswith("ERROR: No plan named nope")
    assert t.find_course("10101").startswith("ERROR:")


def test_server_exposes_exactly_six_tools(config, moodle):
    server = build_server(Tools(config, moodle))
    names = sorted(tool.name for tool in asyncio.run(server.list_tools()))
    assert names == sorted(["get_site_info", "find_course", "list_inbox", "plan_term_shells",
                            "create_term_shells", "verify_term_shells"])


def test_init_creates_workdir_and_config(tmp_path, capsys):
    assert main(["init", "--workdir", str(tmp_path / "w")]) == 0
    assert (tmp_path / "w" / "inbox").is_dir()
    assert "moodle_token" in (tmp_path / "w" / "config.toml").read_text(encoding="utf-8")
    assert main(["init", "--workdir", str(tmp_path / "w")]) == 0
    assert "left unchanged" in capsys.readouterr().out
