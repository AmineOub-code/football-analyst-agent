"""Entraînement et évaluation du modèle xG.

Protocole :
- les penaltys sont traités à part (taux de conversion observé), le modèle ne voit que les autres tirs ;
- validation croisée groupée par match sur Ligue 1 + Coupe du monde 2022, pour choisir le modèle ;
- test final sur l'Euro 2024, jamais vu pendant l'entraînement (compétition plus récente) ;
- comparaison au xG de StatsBomb sur exactement les mêmes tirs ;
- la colonne shots.xg_model reçoit des prédictions hors échantillon (aucun tir n'est prédit par un
  modèle qui l'a vu à l'entraînement).

Usage : python -m football_agent.ml.train
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from football_agent.config import get_settings
from football_agent.ml.features import BOOLEAN, CATEGORICAL, NUMERIC, load_shots

log = logging.getLogger(__name__)
TEST_COMPETITION = "Euro 2024"
SEED = 42


def make_models() -> dict[str, Pipeline]:
    pre_linear = ColumnTransformer(
        [
            ("num", StandardScaler(), NUMERIC + BOOLEAN),
            ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=10), CATEGORICAL),
        ]
    )
    pre_tree = ColumnTransformer(
        [
            ("num", "passthrough", NUMERIC + BOOLEAN),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", min_frequency=10, sparse_output=False),
                CATEGORICAL,
            ),
        ]
    )
    return {
        "logistic_regression": Pipeline([("pre", pre_linear), ("clf", LogisticRegression(max_iter=2000))]),
        "gradient_boosting": Pipeline(
            [
                ("pre", pre_tree),
                (
                    "clf",
                    HistGradientBoostingClassifier(
                        learning_rate=0.05,
                        max_iter=300,
                        max_leaf_nodes=15,
                        min_samples_leaf=40,
                        l2_regularization=1.0,
                        early_stopping=True,
                        validation_fraction=0.15,
                        random_state=SEED,
                    ),
                ),
            ]
        ),
    }


@dataclass
class Scores:
    n_shots: int
    goals: int
    log_loss: float
    brier: float
    roc_auc: float
    ece: float
    xg_total: float

    @classmethod
    def compute(cls, y: np.ndarray, p: np.ndarray) -> Scores:
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return cls(
            n_shots=int(len(y)),
            goals=int(y.sum()),
            log_loss=round(float(log_loss(y, p)), 4),
            brier=round(float(brier_score_loss(y, p)), 4),
            roc_auc=round(float(roc_auc_score(y, p)), 4),
            ece=round(expected_calibration_error(y, p), 4),
            xg_total=round(float(p.sum()), 1),
        )


def expected_calibration_error(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, bins - 1)
    ece = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            ece += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(ece)


def calibration_table(y: np.ndarray, p: np.ndarray, bins: int = 8) -> pd.DataFrame:
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    idx = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, bins - 1)
    rows = [
        {"xg_moyen": p[idx == b].mean(), "taux_de_but": y[idx == b].mean(), "tirs": int((idx == b).sum())}
        for b in range(bins)
        if (idx == b).any()
    ]
    return pd.DataFrame(rows)


def _log_mlflow(name: str, params: dict, metrics: dict, artifacts: list[Path]) -> None:
    import os

    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("DO_NOT_TRACK", "true")
    try:
        import mlflow
    except ImportError:
        log.info("mlflow absent : suivi d'expérience ignoré")
        return
    root = get_settings().data_dir.parent
    # Stockage local par défaut ; MLFLOW_TRACKING_URI permet de viser un serveur MLflow.
    uri = os.environ.get("MLFLOW_TRACKING_URI", f"file://{root / 'mlruns'}")
    try:
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("xg-model")
        with mlflow.start_run(run_name=name):
            mlflow.log_params(params)
            mlflow.log_metrics(metrics)
            for a in artifacts:
                if a.exists():
                    mlflow.log_artifact(str(a))
        log.info("run MLflow enregistré (%s)", uri)
    except Exception as exc:  # le suivi ne doit jamais casser l'entraînement
        log.warning("suivi MLflow ignoré : %s", exc)


def train(db_path: Path | None = None) -> dict:
    s = get_settings()
    db = db_path or s.db_path
    try:
        con = duckdb.connect(str(db))
    except duckdb.IOException as exc:
        raise SystemExit(
            f"Impossible d'écrire dans {db} : la base est ouverte par un autre processus "
            "(l'API ou le serveur MCP ?). Arrêtez-le, puis relancez l'entraînement."
        ) from exc
    shots = load_shots(con)
    y_all = shots["is_goal"].astype(int).to_numpy()

    pens = shots["shot_type"] == "Penalty"
    is_test = shots["competition_label"] == TEST_COMPETITION
    train_df = shots[~pens & ~is_test]
    test_df = shots[~pens & is_test]
    y_train = train_df["is_goal"].astype(int).to_numpy()
    y_test = test_df["is_goal"].astype(int).to_numpy()
    train_pens = shots.loc[pens & ~is_test, "is_goal"]
    # Avec trop peu de penaltys, on prend le taux de conversion habituel du football professionnel (~76 %).
    penalty_rate = float(train_pens.mean()) if len(train_pens) >= 20 else 0.76
    log.info(
        "train %d tirs, test %d tirs, penaltys %d (taux %.3f)",
        len(train_df),
        len(test_df),
        pens.sum(),
        penalty_rate,
    )

    cv = GroupKFold(n_splits=5)
    groups = train_df["match_id"].to_numpy()
    results: dict[str, dict] = {}
    oof: dict[str, np.ndarray] = {}
    for name, model in make_models().items():
        p = cross_val_predict(model, train_df, y_train, groups=groups, cv=cv, method="predict_proba")[:, 1]
        oof[name] = p
        results[name] = {"cv": asdict(Scores.compute(y_train, p))}
        log.info("%s CV : %s", name, results[name]["cv"])

    best = min(results, key=lambda n: results[n]["cv"]["log_loss"])
    log.info("modèle retenu : %s", best)

    # Test final : entraînement sur tout le train, évaluation sur l'Euro 2024.
    final = make_models()[best].fit(train_df, y_train)
    p_test = final.predict_proba(test_df)[:, 1]
    test_scores = Scores.compute(y_test, p_test)
    sb_test = Scores.compute(y_test, test_df["statsbomb_xg"].to_numpy())
    baseline = Scores.compute(y_test, np.full(len(y_test), y_train.mean()))

    # Prédictions hors échantillon pour toute la base : OOF sur le train, modèle final sur le test.
    xg = pd.Series(np.nan, index=shots.index)
    xg[train_df.index] = oof[best]
    xg[test_df.index] = p_test
    xg[pens] = penalty_rate
    con.execute(
        "CREATE OR REPLACE TEMP TABLE pred AS SELECT * FROM (SELECT ?::VARCHAR[] AS id, ?::DOUBLE[] AS xg)",
        [shots["event_id"].tolist(), xg.round(4).tolist()],
    )
    con.execute("""
        UPDATE shots SET xg_model = u.xg
        FROM (SELECT UNNEST(id) AS id, UNNEST(xg) AS xg FROM pred) u WHERE shots.event_id = u.id
    """)
    con.close()

    # Modèle servi par l'API et l'agent : réentraîné sur tous les tirs hors penaltys.
    served = make_models()[best].fit(shots[~pens], y_all[~pens.to_numpy()])
    s.model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": served, "penalty_rate": penalty_rate, "name": best}, s.model_path)

    summary = {
        "selected_model": best,
        "penalty_conversion": round(penalty_rate, 3),
        "cross_validation": {n: r["cv"] for n, r in results.items()},
        "test_euro_2024": {
            "notre_modele": asdict(test_scores),
            "statsbomb_xg": asdict(sb_test),
            "taux_moyen_constant": asdict(baseline),
        },
    }
    s.reports_dir.mkdir(parents=True, exist_ok=True)
    (s.reports_dir / "xg_metrics.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    calib = calibration_table(y_test, p_test)
    plot = _plot_calibration(y_test, p_test, test_df["statsbomb_xg"].to_numpy(), s.reports_dir / "xg_calibration.png")
    _write_report(summary, calib, s.reports_dir / "xg_report.md")
    _log_mlflow(
        best,
        {
            "model": best,
            "test_competition": TEST_COMPETITION,
            "cv_folds": 5,
            "n_features": len(NUMERIC + BOOLEAN + CATEGORICAL),
        },
        {f"test_{k}": v for k, v in asdict(test_scores).items() if isinstance(v, float)}
        | {f"cv_{k}": v for k, v in results[best]["cv"].items() if isinstance(v, float)},
        [s.reports_dir / "xg_metrics.json", s.reports_dir / "xg_report.md", plot],
    )
    return summary


def _plot_calibration(y, p_model, p_sb, out: Path) -> Path:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return out
    fig, ax = plt.subplots(figsize=(5.2, 5))
    ax.plot([0, 1], [0, 1], color="#999999", lw=1, ls="--", label="Calibration parfaite")
    for p, label, color in [(p_model, "Notre modèle", "#1f5fbf"), (p_sb, "xG StatsBomb", "#d95f02")]:
        t = calibration_table(y, p)
        ax.plot(t["xg_moyen"], t["taux_de_but"], marker="o", color=color, label=label)
    ax.set_xlabel("xG prédit (moyenne par groupe de tirs)")
    ax.set_ylabel("Taux de but observé")
    ax.set_title("Calibration sur l'Euro 2024 (jeu de test)")
    ax.set_xlim(0, 0.8)
    ax.set_ylim(0, 0.8)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def _write_report(summary: dict, calib: pd.DataFrame, out: Path) -> None:
    t = summary["test_euro_2024"]
    lines = [
        "# Modèle xG : rapport d'évaluation",
        "",
        "Rapport généré par `python -m football_agent.ml.train`. Ne pas modifier à la main.",
        "",
        f"Modèle retenu en validation croisée : **{summary['selected_model']}**. "
        f"Penaltys : taux de conversion observé de {summary['penalty_conversion']:.1%}, hors modèle.",
        "",
        "## Test sur l'Euro 2024 (compétition jamais vue à l'entraînement, penaltys exclus)",
        "",
        "| Modèle | Log-loss ↓ | Brier ↓ | ROC-AUC ↑ | ECE ↓ | xG total | Buts réels |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, sc in [
        ("Notre modèle", t["notre_modele"]),
        ("xG StatsBomb (référence)", t["statsbomb_xg"]),
        ("Taux moyen constant", t["taux_moyen_constant"]),
    ]:
        lines.append(
            f"| {name} | {sc['log_loss']} | {sc['brier']} | {sc['roc_auc']} | {sc['ece']} | "
            f"{sc['xg_total']} | {sc['goals']} |"
        )
    lines += [
        "",
        "## Validation croisée (5 plis groupés par match, Ligue 1 + Coupe du monde 2022)",
        "",
        "| Modèle | Log-loss | Brier | ROC-AUC | ECE |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, sc in summary["cross_validation"].items():
        lines.append(f"| {name} | {sc['log_loss']} | {sc['brier']} | {sc['roc_auc']} | {sc['ece']} |")
    lines += [
        "",
        "## Calibration sur le jeu de test",
        "",
        "![Calibration](xg_calibration.png)",
        "",
        "| xG moyen du groupe | Taux de but observé | Tirs |",
        "| --- | --- | --- |",
    ]
    for _, r in calib.iterrows():
        lines.append(f"| {r['xg_moyen']:.3f} | {r['taux_de_but']:.3f} | {int(r['tirs'])} |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(json.dumps(train(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
