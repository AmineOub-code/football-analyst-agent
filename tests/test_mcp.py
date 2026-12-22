import asyncio

import pytest

pytest.importorskip("mcp")


def test_mcp_server_exposes_all_tools(toolbox):
    from football_agent.mcp_server import create_server

    server = create_server(toolbox)
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == set(toolbox.as_dict())


def test_mcp_tool_call_returns_data(toolbox):
    from football_agent.mcp_server import create_server

    result = asyncio.run(create_server(toolbox).call_tool("player_stats", {"player": "Messi"}))
    assert "Lionel Messi" in str(result) and "goals" in str(result)


def test_http_mode_listens_on_the_documented_port(toolbox, monkeypatch):
    import uvicorn

    from football_agent import mcp_server

    ports = []

    async def serve(self, *args, **kwargs):
        ports.append(self.config.port)

    monkeypatch.setattr(uvicorn.Server, "serve", serve)
    mcp_server.run_http(mcp_server.create_server(toolbox))
    assert ports == [8765] and "8765" in mcp_server.__doc__
