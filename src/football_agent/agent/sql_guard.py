"""Garde-fou SQL : l'agent ne peut exécuter que des SELECT en lecture seule sur des vues autorisées."""

from __future__ import annotations

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"v_shots", "v_player_stats", "v_team_matches", "matches", "players"}
FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,
    exp.Copy,
    exp.Pragma,
    exp.Set,
    exp.Attach,
    exp.Detach,
)


class UnsafeSQLError(ValueError):
    """Requête refusée : le message est renvoyé tel quel au LLM pour qu'il se corrige."""


def validate_sql(query: str, row_limit: int = 200) -> str:
    """Vérifie la requête et renvoie une version sûre (avec LIMIT). Lève UnsafeSQLError sinon."""
    try:
        statements = sqlglot.parse(query, read="duckdb")
    except sqlglot.errors.ParseError as exc:
        raise UnsafeSQLError(f"SQL invalide : {exc.errors[0]['description'] if exc.errors else exc}") from exc
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise UnsafeSQLError("Une seule requête SELECT est autorisée.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeSQLError("Seules les requêtes SELECT sont autorisées.")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise UnsafeSQLError(f"Instruction interdite : {type(node).__name__}.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if not name:  # fonction de table (read_csv, read_parquet...) ou sous-requête
            raise UnsafeSQLError("Les fonctions de table ne sont pas autorisées.")
        if table.args.get("db") or table.args.get("catalog"):
            raise UnsafeSQLError(f"Référence qualifiée interdite : {table.sql()}.")
        if name not in ALLOWED_TABLES and name not in cte_names:
            raise UnsafeSQLError(
                f"Table inconnue ou interdite : {name}. Tables autorisées : {', '.join(sorted(ALLOWED_TABLES))}."
            )
    for fn in tree.find_all(exp.Anonymous):
        if fn.name.lower().startswith(("read_", "glob", "load", "install")):
            raise UnsafeSQLError(f"Fonction interdite : {fn.name}.")

    limit = tree.args.get("limit")
    if limit is None:
        tree = tree.limit(row_limit)
    else:
        try:
            n = int(limit.expression.this)
            if n > row_limit:
                tree = tree.limit(row_limit)
        except (AttributeError, ValueError, TypeError):
            tree = tree.limit(row_limit)
    return tree.sql(dialect="duckdb")
