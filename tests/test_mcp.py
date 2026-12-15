import asyncio

import pytest

pytest.importorskip("mcp")


def test_mcp_server_exposes_all_tools(toolbox):
    from football_agent.mcp_server import create_server

    server = create_server(toolbox)
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == set(toolbox.as_dict())
