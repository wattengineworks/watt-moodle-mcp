"""Register the seven tools with the MCP server (stdio)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import __version__
from .tools import Tools

INSTRUCTIONS = (
    "Tools for Moodle term setup. Workflow: list_inbox -> plan_term_shells -> "
    "preview_term_shells -> show the preview to the user and wait for their approval -> "
    "create_term_shells -> verify_term_shells. Never call create_term_shells before the user "
    "has seen the preview and said to go ahead. "
    "Always repeat tool results to the user exactly; never invent numbers."
)


def build_server(tools: Tools) -> MCPServer:
    server = MCPServer(name="watt-moodle-mcp", version=__version__, instructions=INSTRUCTIONS)

    @server.tool()
    def get_site_info() -> str:
        """Check the Moodle connection. Returns site name, Moodle version and the web-service user."""
        return tools.get_site_info()

    @server.tool()
    def find_course(query: str) -> str:
        """Look up one course by ID number or short name, e.g. 10101.202710. Read only."""
        return tools.find_course(query)

    @server.tool()
    def list_inbox() -> str:
        """List the CSV files waiting in the inbox folder."""
        return tools.list_inbox()

    @server.tool()
    def plan_term_shells(file: str) -> str:
        """Validate an SIS CSV from the inbox and save a plan. Changes nothing in Moodle. file = file name only."""
        return tools.plan_term_shells(file)

    @server.tool()
    def preview_term_shells(plan_id: str) -> str:
        """Show what create_term_shells would create for a saved plan. Read only: changes nothing in Moodle."""
        return tools.preview_term_shells(plan_id)

    @server.tool()
    def create_term_shells(plan_id: str) -> str:
        """WRITES to Moodle: create the categories and hidden courses in a saved plan. Only call after the user approved the preview."""
        return tools.create_term_shells(plan_id)

    @server.tool()
    def verify_term_shells(plan_id: str) -> str:
        """Check Moodle against a plan that was run, write the report, and file the CSV."""
        return tools.verify_term_shells(plan_id)

    return server
