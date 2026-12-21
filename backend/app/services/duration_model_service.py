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
import shap

MODEL_ARTIFACT_PATH = Path(__file__).resolve().parents[1] / "artifacts" / "duration_model.joblib"
FEATURE_COLUMNS = ("weight", "base_time", "players_count", "new_players_ratio", "text_heaviness", "min_playtime", "optimal_player", "playtime_span", "players_vs_opt", "base_x_players", "base_x_new")
SHAP_FEATURE_GROUPS = {"Czas pudełkowy i widełki":("base_time", "min_playtime", "playtime_span"), "Złożoność gry i tekst":("weight", "text_heaviness"), "Liczba graczy przy stole":("players_count", "optimal_player", "players_vs_opt", "base_x_players"), "Nowi gracze przy stole":("new_players_ratio", "base_x_new")}
TARGET_COLUMN = "real_length"
GROUP_COLUMN = "bgg_id"
GAMES_JSON_PATH = Path(__file__).resolve().parents[2] / "data" / "processed" / "top5000_games.json"

def load_offline_plays_dataset(csv_path: Path = PLAY_CSV_PATH) -> pd.DataFrame:
    plays_df = load_plays_dataframe(csv_path)
    mask = ~plays_df["is_online"].astype(bool)
    plays_df = plays_df[mask].copy()

    with open(GAMES_JSON_PATH, mode="r", encoding="utf-8") as f:
        games_data = json.load(f)

    games_meta_df = pd.DataFrame(games_data)[["bgg_id", "min_playtime", "max_playtime", "optimal_player", "year_published"]]
    plays_df = plays_df.merge(games_meta_df, on="bgg_id", how="left")

    plays_df = add_engineered_features(plays_df)

    plays_df = plays_df.dropna(subset=[*FEATURE_COLUMNS, TARGET_COLUMN, GROUP_COLUMN]).reset_index(drop=True)

    return plays_df

def evaluate_temporal_holdout(df: pd.DataFrame, cutoff_year: int = 2021) -> dict[str, Any]:
    train_mask = df["year_published"].notna() & (df["year_published"] < cutoff_year)
    test_mask = df["year_published"].notna() & (df["year_published"] >= cutoff_year)

    train_idx = np.flatnonzero(train_mask.to_numpy())
    test_idx = np.flatnonzero(test_mask.to_numpy())

    if train_idx.size == 0 or test_idx.size == 0: return {}

    results = evaluate_on_split(df[list(FEATURE_COLUMNS)], df[TARGET_COLUMN], train_idx, test_idx)

    results["split_info"] = {
        "cutoff_year":cutoff_year,
        "train_games": int(df.iloc[train_idx][GROUP_COLUMN].nunique()),
        "test_games": int(df.iloc[test_idx][GROUP_COLUMN].nunique()),
        "train_plays": int(len(train_idx)),
        "test_plays": int(len(test_idx)),
    }

    return results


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
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    mae = float(round(mean_absolute_error(yt, yp), 2))
    mape = float(round(np.mean((np.abs(yt - yp) / np.clip(yt, 1e-6, None)) * 100), 2))
    rmse = float(round(root_mean_squared_error(yt, yp), 2))
    r2 = float(round(r2_score(yt, yp), 4))
    r2_log = float(round(r2_score(np.log1p(yt), np.log1p(np.clip(yp, 0, None))), 4))
    within_30m = float(round(np.mean(np.abs(np.asarray(yt) - np.asarray(yp)) <= 30), 4))

    return {
        "mae":mae,
        "mape":mape,
        "rmse":rmse,
        "r2":r2,
        "r2_log":r2_log,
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

def compute_bucket_metrics(df_eval: pd.DataFrame, y_pred) -> dict[str, dict[str, float | int]]:
    yp = np.asarray(y_pred, dtype=float)
    base = df_eval["base_time"].to_numpy(dtype=float)
    yt = df_eval[TARGET_COLUMN].to_numpy(dtype=float)

    masks = {
        "<=45m":base <= 45,
        "46-120m": (base > 45) & (base <= 120),
        "121-180m": (base > 120) & (base <= 180),
        ">180m": base > 180
    }

    results = {}
    for (label, bucket_mask) in masks.items():
        if not np.any(bucket_mask): continue
        reg = compute_regression_metrics(yt[bucket_mask], yp[bucket_mask])
        reg["count"] = int(np.sum(bucket_mask))
        results[label] = reg
    return results

def build_candidate_models() -> dict[str, Any]:
    return {
        "ridge": Pipeline([("scaler",StandardScaler()), ("model",Ridge(alpha=1.0))]),
        "random_forest": RandomForestRegressor(n_estimators=200, max_depth=20, min_samples_leaf=20, random_state=42, n_jobs=-1),
        "hist_gradient_boosting": HistGradientBoostingRegressor(max_depth=4, min_samples_leaf=100, max_iter=300, learning_rate=0.03, l2_regularization=20.0, random_state=42),
        "hist_gradient_boosting_log": TransformedTargetRegressor(HistGradientBoostingRegressor(max_depth=4, min_samples_leaf=100, max_iter=300, learning_rate=0.03, l2_regularization=20.0, random_state=42), func=np.log1p, inverse_func=np.expm1, check_inverse=False)
    }

def summarize_fold_metrics(fold_results: list[dict[str, float]]) -> dict[str, dict[str, float]]:
    if not fold_results: return {}
    summary = {}
    for key in fold_results[0].keys():
        values = []
        for r in fold_results:
            values.append(r[key])
        values = np.asarray(values, dtype=float)

        mean_val = np.mean(values)
        if len(values) > 1:
            std_val = np.std(values, ddof=1)
        else: std_val = 0.0

        digits = 2 if key in ("mae", "mape", "rmse") else 4

        summary[key] = {
            "mean":float(round(mean_val, digits)),
            "std":float(round(std_val, digits))
        }
    return summary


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
    splits = list(gkf.split(X, y, groups=groups))
    base_play_folds = []
    base_cfg_folds = []
    for _, test_idx in splits:
        base_play_folds.append(compute_regression_metrics(y.iloc[test_idx], df["base_time"].iloc[test_idx]))
        base_cfg_folds.append(compute_config_metrics(df.iloc[test_idx], df["base_time"].iloc[test_idx]))

    group_kfold_5: dict[str, Any] = {
        "box_time_baseline": {
            "per_play": compute_regression_metrics(y, df["base_time"]),
            "per_game_config": compute_config_metrics(df, df["base_time"]),
            "by_bucket": compute_bucket_metrics(df, df["base_time"]),
            "per_play_folds_summary": summarize_fold_metrics(base_play_folds),
            "per_game_config_folds_summary": summarize_fold_metrics(base_cfg_folds),
        }
    }

    oof_preds_by_model = {}
    for name in build_candidate_models():
        oof_preds = np.empty(len(df), dtype=float)
        per_play_folds = []
        per_game_config_folds = []
        for train_idx, test_idx in splits:
            model = build_candidate_models()[name]
            model.fit(X.iloc[train_idx], y.iloc[train_idx])
            preds = model.predict(X.iloc[test_idx])
            preds = np.clip(preds, 5, None)
            oof_preds[test_idx] = preds
            per_play_folds.append(compute_regression_metrics(y.iloc[test_idx], preds))
            per_game_config_folds.append(compute_config_metrics(df.iloc[test_idx], preds))

        oof_preds_by_model[name] = oof_preds

        group_kfold_5[name] = {
            "per_play": compute_regression_metrics(y, oof_preds),
            "per_game_config": compute_config_metrics(df, oof_preds),
            "by_bucket": compute_bucket_metrics(df, oof_preds),
            "per_play_folds_summary": summarize_fold_metrics(per_play_folds),
            "per_game_config_folds_summary": summarize_fold_metrics(per_game_config_folds),
        }

    temporal_holdout = evaluate_temporal_holdout(df)

    return {
        "random_80_20":random_80_20,
        "group_by_game": group_by_game,
        "group_kfold_5": group_kfold_5,
        "temporal_holdout_2021":temporal_holdout,
        "oof_preds_by_model":oof_preds_by_model
    }

def audit_box_time_outliers(df: pd.DataFrame, low_ratio: float = 0.6, high_ratio: float = 1.4):
    df_gb = df.groupby(by=[GROUP_COLUMN, "game_title"], as_index=False)
    summary = df_gb.agg(plays_count=(TARGET_COLUMN, "count"), base_time = ("base_time", "first"), weight=("weight", "first"), year_published = ("year_published", "first"), median_real_length = (TARGET_COLUMN, "median"), median_ratio = ("paralysis_ratio", "median"))

    summary["abs_ratio_dev"] = (summary["median_ratio"] - 1.0).abs()

    mask = ((summary["median_ratio"] < low_ratio) | (summary["median_ratio"] > high_ratio))

    outliers = summary[mask]

    outliers_sorted = outliers.sort_values(by="abs_ratio_dev", ascending=False).round(decimals = {"weight":1, "median_real_length":1, "median_ratio":2, "abs_ratio_dev":2})

    return outliers_sorted.to_dict(orient="records")

def evaluate_outlier_trim_curve(df: pd.DataFrame, model_name: str, trim_fraction:tuple[float,[...]] = (0.0, 0.05, 0.10, 0.15)) -> list[dict[str, Any]]:
    df_gb = df.groupby(by=GROUP_COLUMN)
    ranked_ids = (df_gb["paralysis_ratio"].median() -1.0).abs().sort_values(ascending=False).index.tolist()

    results = []
    for frac in trim_fraction:
        n_drop = int(round(len(ranked_ids) * frac))
        keep_ids = set(ranked_ids[n_drop:])
        mask = df[GROUP_COLUMN].isin(values=keep_ids)
        sub_df = df[mask].reset_index(drop=True)

        X_sub = sub_df[list(FEATURE_COLUMNS)]
        y_sub = sub_df[TARGET_COLUMN]
        groups_sub = sub_df[GROUP_COLUMN]
        oof_preds = np.empty(shape=len(sub_df), dtype=float)

        gkf = GroupKFold(n_splits=5)
        for (train_idx, test_idx) in gkf.split(X=X_sub, y=y_sub, groups=groups_sub):
            model = build_candidate_models()[model_name]
            model.fit(X_sub.iloc[train_idx], y_sub.iloc[train_idx])
            preds = model.predict(X_sub.iloc[test_idx])
            preds = np.clip(preds, 5, None)
            oof_preds[test_idx] = preds

        results.append({
            "trim_fraction":float(frac),
            "dropped_games":n_drop,
            "games_remaining": int(sub_df[GROUP_COLUMN].nunique()),
            "plays_remaining": int(len(sub_df)),
            "per_play": compute_regression_metrics(y_sub, oof_preds),
            "per_game_config":compute_config_metrics(sub_df,oof_preds)
        })
    return results

def compute_conformal_quantile(df_eval: pd.DataFrame, y_pred, coverage:float = 0.90, min_plays: int= 20) -> float:
    eval_df = pd.DataFrame({
        "bgg_id": df_eval["bgg_id"].to_numpy(),
        "players_count": df_eval["players_count"].to_numpy(),
        "y_true": df_eval[TARGET_COLUMN].to_numpy(),
        "y_pred": np.asarray(y_pred),
    })

    grouped = (eval_df.groupby(["bgg_id", "players_count"], as_index=False).agg(y_true_mean=("y_true", "mean"),
                                                                                y_pred_mean=("y_pred", "mean"),
                                                                                plays_count=("y_true", "count")))

    grouped = grouped[grouped["plays_count"] >= min_plays]

    grouped["y_pred_mean"] = np.clip(grouped["y_pred_mean"]  , 5, None)

    yt_mean = np.log1p(grouped["y_true_mean"])
    yp_mean = np.log1p(grouped["y_pred_mean"])
    scores = np.abs(yt_mean - yp_mean)

    n_calib = len(scores)
    level = min(np.ceil((n_calib + 1) * coverage) / n_calib, 1.0)
    q_log = np.quantile(scores, level)

    return float(round(q_log, 4))

def train_and_save_duration_model(artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str,Any]:
    df = load_offline_plays_dataset()
    metrics = evaluate_duration_models(df)
    oof_preds_by_model  = metrics.pop("oof_preds_by_model")
    candidates = build_candidate_models()
    kfold_metrics = metrics["group_kfold_5"]

    winner_name = min(("random_forest", "hist_gradient_boosting", "hist_gradient_boosting_log"), key=lambda name: kfold_metrics[name]["per_game_config"]["mae"])

    conformal_q = compute_conformal_quantile(df, oof_preds_by_model[winner_name], 0.90)
    outlier_audit = audit_box_time_outliers(df)
    outlier_trim_curve = evaluate_outlier_trim_curve(df, winner_name)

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
        "games_count": int(df[GROUP_COLUMN].nunique()),
        "conformal_q":conformal_q,
        "conformal_coverage":0.90,
        "outlier_audit":outlier_audit,
        "outlier_trim_curve":outlier_trim_curve
    }

    joblib.dump(artifact_bundle, artifact_path)

    return {
        "artifact_path": str(artifact_path),
        "model_name": winner_name,
        "rows_count": len(df),
        "games_count": int(df[GROUP_COLUMN].nunique()),
        "metrics": metrics,
        "conformal_q": conformal_q,
        "conformal_coverage": 0.90,
        "outlier_audit": outlier_audit,
        "outlier_trim_curve": outlier_trim_curve
    }

@lru_cache(maxsize=2)
def load_duration_artifact(artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    if not artifact_path.exists(): raise FileNotFoundError(f"Brak modelu w {artifact_path}")
    return joblib.load(artifact_path)

@lru_cache(maxsize=2)
def load_duration_explainer(artifact_path: Path = MODEL_ARTIFACT_PATH):
    bundle = load_duration_artifact(artifact_path = artifact_path)
    raw_model = bundle["model"]
    if isinstance(raw_model, TransformedTargetRegressor):
        tree_model = raw_model.regressor_
    else:
        tree_model = raw_model

    return shap.TreeExplainer(tree_model)

def explain_duration_prediction(features_df: pd.DataFrame, artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    explainer = load_duration_explainer(artifact_path=artifact_path)
    row_values = explainer.shap_values(features_df)[0]
    baseline_minutes = float(np.ravel(explainer.expected_value)[0])
    zip_df = zip(features_df.columns, row_values)

    feature_impacts = {}
    for (col_name, val) in zip_df:
        feature_impacts[col_name] = float(val)

    factors = []
    for (label, cols) in SHAP_FEATURE_GROUPS.items():
        group_sum = 0.0
        for col in cols:
            group_sum += feature_impacts.get(col, 0.0)
        factors.append({"label":label, "impact_minutes":float(round(group_sum, 1))})

    factors.sort(key = lambda item:abs(item["impact_minutes"]), reverse=True)

    return {
        "baseline_minutes":float(round(baseline_minutes,1)),
        "factors":factors
    }

def predict_duration(weight: float, base_time: int | float, players_count: int, new_players_ratio: float, text_heaviness: int | None = None, min_playtime: int | None = None, max_playtime: int | None = None, optimal_player: int | None = None, artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    bundle = load_duration_artifact(artifact_path)
    data = pd.DataFrame([{"weight":weight, "base_time":base_time, "players_count":players_count, "new_players_ratio":new_players_ratio, "text_heaviness":text_heaviness, "min_playtime":min_playtime, "max_playtime":max_playtime, "optimal_player":optimal_player}])
    features_df = add_engineered_features(data)[bundle["feature_columns"]]
    explanation = explain_duration_prediction(features_df, artifact_path)
    raw_pred = float(bundle["model"].predict(features_df)[0])
    lower_bound = max(5.0, 0.5 * base_time)
    upper_bound = max(lower_bound, 2.5*base_time)
    was_clamped = raw_pred < lower_bound or raw_pred > upper_bound
    clamped_pred = float(np.clip(raw_pred, lower_bound, upper_bound))
    predicted_minutes = int(round(clamped_pred))

    conformal_q = bundle.get("conformal_q")
    conformal_coverage = bundle.get("conformal_coverage")

    if conformal_q is not None:
        interval_low_minutes = max(int(np.floor(np.expm1(np.log1p(clamped_pred) - conformal_q))), 5)
        interval_high_minutes = max(int(np.ceil(np.expm1(np.log1p(clamped_pred) + conformal_q))), interval_low_minutes)
    else:
        interval_low_minutes = None
        interval_high_minutes = None

    return {
        "predicted_duration_minutes": predicted_minutes,
        "base_time": int(round(base_time)),
        "delta_minutes": int(round(predicted_minutes - base_time)),
        "predicted_ratio": round(predicted_minutes / base_time, 2) if base_time > 0 else None,
        "will_extend": bool(base_time > 0 and (predicted_minutes / base_time) > 1.1),
        "interval_low_minutes":interval_low_minutes,
        "interval_high_minutes":interval_high_minutes,
        "conformal_coverage":conformal_coverage,
        "was_clamped":was_clamped,
        "baseline_minutes":explanation["baseline_minutes"],
        "factors":explanation["factors"]
    }

def predict_duration_for_game(game: Game, players_count: int, new_players_count: int = 0, artifact_path: Path = MODEL_ARTIFACT_PATH) -> dict[str, Any]:
    if players_count < 1 or not (0 <= new_players_count <= players_count): raise ValueError("Podano złą liczbę graczy")
    new_players_ratio = new_players_count / players_count

    base_time = 60
    for candidate in (game.optimal_playtime, game.max_playtime, game.min_playtime):
        if candidate is not None and candidate > 0:
            base_time = candidate
            break

    if game.weight is not None:
        weight = float(game.weight)
    else:
        raise ValueError("Podana gra nie nadaje się do wyliczenia jej przybliżonej długości rozgrywki")

    result = predict_duration(weight, base_time, players_count, new_players_ratio, game.text_heaviness, game.min_playtime, game.max_playtime, game.optimal_player, artifact_path)

    result["new_players_ratio"] = round(new_players_ratio, 2)

    return result
