"""Démo navigateur : export des données et parité des outils JavaScript avec les outils Python.

Le test de parité exécute les mêmes appels d'outils des deux côtés sur la base synthétique
(demo/tests/run_tools.js avec Node) et compare les résultats. Il est ignoré si Node est absent.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from football_agent.demo.export import BODIES, DEFENDERS, build_payload, write_js

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def payload(trained, toolbox):
    from football_agent.config import get_settings

    s = get_settings()
    return build_payload(s.db_path, s.model_path)


def test_payload_structure(payload):
    n_shots = len(payload["shots"]["m"])
    assert n_shots > 0
    assert all(len(col) == n_shots for col in payload["shots"].values())
    assert payload["comps"] == ["Ligue 1 2021/2022", "Ligue 1 2022/2023", "Coupe du monde 2022", "Euro 2024"]
    assert len(payload["pstats"][0]) == len(payload["pstatsCols"])
    grid = payload["xgGrid"]
    assert set(grid["values"]) == {f"{b}|{d}" for b in BODIES for d in DEFENDERS}
    assert all(len(v) == grid["nx"] * grid["ny"] for v in grid["values"].values())
    assert all(0 <= x <= 1000 for v in grid["values"].values() for x in v)


def test_write_js_defines_global(payload, tmp_path):
    out = tmp_path / "data.js"
    size = write_js(payload, out)
    text = out.read_text(encoding="utf-8")
    assert size == len(text.encode("utf-8"))
    assert "root.FA_DATA = data" in text and "module.exports = data" in text
    body = text[text.index("var data = ") + len("var data = ") : text.index(";\n  if (typeof module")]
    assert json.loads(body)["version"] == 1


def test_grid_matches_predict_xg(payload, toolbox):
    """Aux nœuds de la grille, la démo donne exactement le xG de l'outil predict_xg."""
    g = payload["xgGrid"]
    for x, y, body, n_def in [(108, 40, "Right Foot", 1), (100, 30, "Head", 0), (114, 50, "Left Foot", 2)]:
        i, j = (x - g["x0"]) // g["step"], (y - g["y0"]) // g["step"]
        demo = g["values"][f"{body}|{n_def}"][j * g["nx"] + i] / g["scale"]
        tool = toolbox.predict_xg(x, y, body_part=body, defenders_in_cone=n_def)["xg"]
        assert demo == pytest.approx(tool, abs=1e-3)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_js_tools_match_python_tools(payload, toolbox, tmp_path):
    data_js = tmp_path / "data.js"
    write_js(payload, data_js)
    players = toolbox.db.df("SELECT DISTINCT player FROM v_player_stats ORDER BY 1")["player"].tolist()[:15]
    teams = payload["teams"][: payload["nMatchTeams"]]
    comps = [None, *payload["comps"]]
    cases: list[list] = []
    for k, p in enumerate(players):
        c = comps[k % len(comps)]
        cases += [["player_stats", {"player": p, "competition": c}], ["shot_map", {"player": p, "competition": c}]]
    for t in teams:
        cases += [["team_results", {"team": t}], ["shot_map", {"team": t}]]
    cases.append(["predict_xg", {"x": 108, "y": 40, "shot_type": "Penalty"}])
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    out = subprocess.check_output(
        ["node", str(ROOT / "demo" / "tests" / "run_tools.js"), str(data_js), str(tmp_path / "cases.json")], timeout=120
    )
    js = json.loads(out)
    py = [json.loads(json.dumps(getattr(toolbox, name)(**args), default=str)) for name, args in cases]

    def canon(o):
        if isinstance(o, dict):
            return {
                k: canon(v) for k, v in o.items() if not k.startswith("_") and k not in ("candidates", "note", "method")
            }
        if isinstance(o, list):
            return sorted((canon(v) for v in o), key=lambda v: json.dumps(v, sort_keys=True, default=str))
        if isinstance(o, float):
            return round(o, 6)
        return o

    def first_diff(a, b, path=""):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                d = first_diff(a.get(k), b.get(k), f"{path}.{k}")
                if d:
                    return d
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b, strict=True)):
                d = first_diff(x, y, f"{path}[{i}]")
                if d:
                    return d
        elif a != b:
            return f"{path}: python={a!r} js={b!r}"
        return None

    for (name, args), a, b in zip(cases, py, js, strict=True):
        assert canon(a) == canon(b), f"{name}({args}) {first_diff(canon(a), canon(b))}"
