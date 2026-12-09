from app.models.game import Game
from pathlib import Path
import pandas as pd
from app.services.eda_service import PLAY_CSV_PATH, load_plays_dataframe
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from typing import Any
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.model_selection import ShuffleSplit, GroupShuffleSplit, GroupKFold
from sklearn.compose import TransformedTargetRegressor
import json
import numpy as np
import joblib
from functools import lru_cache

MODEL_ARTIFACT_PATH = Path(__file__).resolve().parents[1] / "artifacts" / "duration_model.joblib"
FEATURE_COLUMNS = ("weight", "base_time", "players_count", "new_players_ratio", "text_heaviness", "min_playtime", "optimal_player", "playtime_span", "players_vs_opt", "base_x_players", "base_x_new")
TARGET_COLUMN = "real_length"
GROUP_COLUMN = "bgg_id"
GAMES_JSON_PATH = Path(__file__).resolve().parents[2] / "data" / "processed" / "top5000_games.json"

def load_offline_plays_dataset(csv_path: Path = PLAY_CSV_PATH) -> pd.DataFrame:
    plays_df = load_plays_dataframe(csv_path)
    mask = ~plays_df["is_online"].astype(bool)
    plays_df = plays_df[mask].copy()

    with open(GAMES_JSON_PATH, mode="r", encoding="utf-8") as f:
        games_data = json.load(f)

    games_meta_df = pd.DataFrame(games_data)[["bgg_id", "min_playtime", "max_playtime", "optimal_player"]]
    plays_df = plays_df.merge(games_meta_df, on="bgg_id", how="left")

    plays_df = add_engineered_features(plays_df)

    plays_df = plays_df.dropna(subset=[*FEATURE_COLUMNS, TARGET_COLUMN, GROUP_COLUMN]).reset_index(drop=True)

    return plays_df

def add_engineered_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "text_heaviness" not in df.columns:
        df["text_heaviness"] = 3
    else:
        df["text_heaviness"] = df["text_heaviness"].fillna(3)

    if "min_playtime" not in df.columns:
        df["min_playtime"] = df["base_time"]
    else:
        df["min_playtime"] = df["min_playtime"].fillna(df["base_time"])

    if "max_playtime" not in df.columns:
        df["max_playtime"] = df["base_time"]
    else:
        df["max_playtime"] = df["max_playtime"].fillna(df["base_time"])

    if "optimal_player" not in df.columns:
        df["optimal_player"] = 4
    else:
        df["optimal_player"] = df["optimal_player"].fillna(4)

    df["playtime_span"] = (df["max_playtime"] - df["min_playtime"]).clip(lower=0)
    df["players_vs_opt"] = df["players_count"] - df["optimal_player"]
    df["base_x_players"] = df["base_time"] * df["players_count"]
    df["base_x_new"] = df["base_time"] * df["new_players_ratio"]

    return df

def compute_regression_metrics(y_true, y_pred) -> dict[str, float]:
    mae = float(round(mean_absolute_error(y_true, y_pred), 2))
    rmse = float(round(root_mean_squared_error(y_true, y_pred), 2))
    r2 = float(round(r2_score(y_true, y_pred), 4))
    within_30m = float(round(np.mean(np.abs(np.asarray(y_true) - np.asarray(y_pred)) <= 30), 4))

    return {
        "mae":mae,
        "rmse":rmse,
        "r2":r2,
        "within_30m":within_30m
    }

def compute_config_metrics(df_eval: pd.DataFrame, y_pred, min_plays: int=20) -> dict[str, float]:
    eval_df = pd.DataFrame({
        "bgg_id": df_eval["bgg_id"].to_numpy(),
        "players_count": df_eval["players_count"].to_numpy(),
        "y_true": df_eval[TARGET_COLUMN].to_numpy(),
        "y_pred": np.asarray(y_pred),
    })

    grouped = (eval_df.groupby(["bgg_id", "players_count"], as_index=False).agg(y_true_mean=("y_true", "mean"), y_pred_mean=("y_pred", "mean"), plays_count=("y_true", "count")))

    grouped = grouped[grouped["plays_count"] >= min_plays]

    return compute_regression_metrics(grouped["y_true_mean"], grouped["y_pred_mean"])

def build_candidate_models() -> dict[str, Any]:
    return {
        "ridge": Pipeline([("scaler",StandardScaler()), ("model",Ridge(alpha=1.0))]),
        "random_forest": RandomForestRegressor(n_estimators=200, max_depth=20, min_samples_leaf=20, random_state=42, n_jobs=-1),
        "hist_gradient_boosting_log": TransformedTargetRegressor(regressor=HistGradientBoostingRegressor(max_depth=4, min_samples_leaf=80, max_iter=120, learning_rate=0.05, random_state=42), func=np.log1p, inverse_func=np.expm1)
    }

def evaluate_on_split(X: pd.DataFrame, y: pd.Series, train_idx, test_idx) -> dict[str, dict[str, float]]:
    X_train = X.iloc[train_idx]
    y_train = y.iloc[train_idx]

    X_test = X.iloc[test_idx]
    y_test = y.iloc[test_idx]

    results = {"box_time_baseline":compute_regression_metrics(y_test, X_test["base_time"])}

    for name, model in build_candidate_models().items():
        model.fit(X_train, y_train)
        preds = model.predict(X_test)
        preds = np.clip(preds, 5, None)
        results[name] = compute_regression_metrics(y_test, preds)

    return results

def evaluate_duration_models(df: pd.DataFrame) -> dict[str, Any]:
    X = df[list(FEATURE_COLUMNS)]
    y = df[TARGET_COLUMN]
    groups = df[GROUP_COLUMN]

    random_splitter = ShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    group_splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)

    rand_train_idx, rand_test_idx = next(random_splitter.split(X, y))
    grp_train_idx, grp_test_idx = next(group_splitter.split(X, y, groups=groups))

    random_80_20 = evaluate_on_split(X, y, rand_train_idx, rand_test_idx)
    group_by_game = evaluate_on_split(X, y, grp_train_idx, grp_test_idx)

    gkf = GroupKFold(n_splits=5)
    group_kfold_5: dict[str, Any] = {
        "box_time_baseline": {
            "per_play": compute_regression_metrics(y, df["base_time"]),
            "per_game_config": compute_config_metrics(df, df["base_time"])
        }
    }

    for name in build_candidate_models():
        oof_preds = np.empty(len(df), dtype=float)
        for train_idx, test_idx in gkf.split(X, y, groups=groups):
            model = build_candidate_models()[name]
            model.fit(X.iloc[train_idx], y.iloc[train_idx])
            preds = model.predict(X.iloc[test_idx])
            oof_preds[test_idx] = np.clip(preds,5 ,None)

        group_kfold_5[name] = {
            "per_play": compute_regression_metrics(y, oof_preds),
            "per_game_config": compute_config_metrics(df, oof_preds)
        }

    return {
        "random_80_20":random_80_20,
        "group_by_game": group_by_game,
        "group_kfold_5": group_kfold_5
    }

def train_and_save_duration_model(artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str,Any]:
    df = load_offline_plays_dataset()
    metrics = evaluate_duration_models(df)
    candidates = build_candidate_models()
    kfold_metrics = metrics["group_kfold_5"]

    winner_name = min(candidates.keys(), key=lambda name: kfold_metrics[name]["per_game_config"]["mae"])

    model = candidates[winner_name]

    X = df[list(FEATURE_COLUMNS)]
    y = df[TARGET_COLUMN]
    model.fit(X, y)

    artifact_path.parent.mkdir(parents=True, exist_ok=True)

    artifact_bundle = {
        "model": model,
        "model_name": winner_name,
        "feature_columns": list(FEATURE_COLUMNS),
        "metrics": metrics,
        "rows_count": len(df),
        "games_count": int(df[GROUP_COLUMN].nunique())
    }

    joblib.dump(artifact_bundle, artifact_path)

    return {"artifact_path": str(artifact_path), "model_name": winner_name, "rows_count": len(df), "games_count": int(df[GROUP_COLUMN].nunique()), "metrics": metrics}

@lru_cache(maxsize=2)
def load_duration_artifact(artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    if not artifact_path.exists(): raise FileNotFoundError(f"Brak modelu w {artifact_path}")
    return joblib.load(artifact_path)

def predict_duration(weight: float, base_time: int | float, players_count: int, new_players_ratio: float, text_heaviness: int | None = None, min_playtime: int | None = None, max_playtime: int | None = None, optimal_player: int | None = None, artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    bundle = load_duration_artifact(artifact_path)
    data = pd.DataFrame([{"weight":weight, "base_time":base_time, "players_count":players_count, "new_players_ratio":new_players_ratio, "text_heaviness":text_heaviness, "min_playtime":min_playtime, "max_playtime":max_playtime, "optimal_player":optimal_player}])
    features_df = add_engineered_features(data)[bundle["feature_columns"]]
    raw_pred = float(bundle["model"].predict(features_df)[0])
    predicted_minutes = int(round(float(np.clip(raw_pred, 5, None))))

    return {
        "predicted_duration_minutes": predicted_minutes,
        "base_time": int(round(base_time)),
        "delta_minutes": int(round(predicted_minutes - base_time)),
        "predicted_ratio": round(predicted_minutes / base_time, 2) if base_time > 0 else None,
        "will_extend": bool(base_time > 0 and (predicted_minutes / base_time) > 1.1)
    }

def predict_duration_for_game(game: Game, players_count: int, new_players_count: int = 0, artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    if players_count < 1 or not (0 <= new_players_count <= players_count): raise ValueError("Podano złą ilość graczy")
    new_players_ratio = new_players_count / players_count

    base_time = 60
    for candidate in (game.optimal_playtime, game.max_playtime, game.min_playtime):
        if candidate is not None and candidate > 0:
            base_time = candidate
            break

    if game.weight is not None:
        weight = float(game.weight)
    else:
        raise ValueError("Podana gra nie nadaję się do wyliczenia jej przybliżonej długości rozgrywki")

    result = predict_duration(weight, base_time, players_count, new_players_ratio, game.text_heaviness, game.min_playtime, game.max_playtime, game.optimal_player, artifact_path)

    result["new_players_ratio"] = round(new_players_ratio, 2)

    return result
