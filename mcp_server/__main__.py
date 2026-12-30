"""
Claude Code starts this by itself (.mcp.json) and talks to it over stdin and stdout.

    python -m mcp_server
"""

import sys

from app.core.config import settings
from app.core.logging import setup_logging
from mcp_server.server import server

if __name__ == "__main__":
    # stdout is the line to Claude Code: one log message on it would break the conversation.
    setup_logging(settings.log_level, settings.log_json, stream=sys.stderr)
    server.run()
