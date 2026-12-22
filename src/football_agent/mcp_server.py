"""Serveur MCP : expose les outils d'analyse à n'importe quel client MCP (Claude Desktop, IDE, autre agent).

Lancement : fa-mcp            (transport stdio)
            fa-mcp --http     (transport streamable HTTP sur le port 8765)

Exemple de configuration client :
    {"mcpServers": {"football": {"command": "fa-mcp"}}}
"""

from __future__ import annotations

import argparse

from football_agent.agent.tools import FootballDB, Toolbox

try:  # SDK MCP 2.x
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # SDK MCP 1.x
    from mcp.server.fastmcp import FastMCP as _Server

HTTP_PORT = 8765  # 8000 est déjà pris par l'API

INSTRUCTIONS = (
    "Outils d'analyse football sur les données StatsBomb Open Data : matchs du PSG en Ligue 1 2021-2023, "
    "Coupe du monde 2022 et Euro 2024. Statistiques de joueurs, résultats d'équipes, cartes des tirs, "
    "prédiction de xG et requêtes SQL en lecture seule."
)


def create_server(toolbox: Toolbox | None = None):
    tb = toolbox or Toolbox(FootballDB())
    server = _Server(name="football-analyst", instructions=INSTRUCTIONS)
    for name, fn in tb.as_dict().items():
        server.add_tool(fn, name=name, description=fn.__doc__)
    return server


def run_http(server) -> None:
    if hasattr(getattr(server, "settings", None), "port"):  # SDK MCP 1.x : le port est un réglage du serveur
        server.settings.port = HTTP_PORT
        server.run(transport="streamable-http")
    else:  # SDK MCP 2.x : le port est un argument de run()
        server.run(transport="streamable-http", port=HTTP_PORT)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serveur MCP football-analyst")
    parser.add_argument("--http", action="store_true", help="transport streamable HTTP au lieu de stdio")
    args = parser.parse_args()
    server = create_server()
    if args.http:
        run_http(server)
    else:
        server.run()


if __name__ == "__main__":
    main()
