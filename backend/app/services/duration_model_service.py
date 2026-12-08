from pathlib import Path
import pandas as pd
from app.services.eda_service import PLAY_CSV_PATH, load_plays_dataframe
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from typing import Any
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import ShuffleSplit, GroupShuffleSplit

MODEL_ARTIFACT_PATH = Path(__file__).resolve().parents[1] / "artifacts" / "duration_model.joblib"
FEATURE_COLUMNS = ("weight", "base_time", "players_count", "new_players_ratio", "text_heaviness")
TARGET_COLUMN = "real_length"
GROUP_COLUMN = "bgg_id"

def load_offline_plays_dataset(csv_path: Path = PLAY_CSV_PATH) -> pd.DataFrame:
    plays_df = load_plays_dataframe(csv_path)
    mask = ~plays_df["is_online"].astype(bool)
    plays_df = plays_df[mask].dropna(subset=[*FEATURE_COLUMNS, TARGET_COLUMN, GROUP_COLUMN]).reset_index(drop=True)
    return plays_df

def compute_regression_metrics(y_true, y_pred) -> dict[str, float]:
    mae = float(round(mean_absolute_error(y_true, y_pred), 2))
    rmse = float(round(root_mean_squared_error(y_true, y_pred), 2))
    r2 = float(round(r2_score(y_true, y_pred), 4))

    return {
        "mae":mae,
        "rmse":rmse,
        "r2":r2
    }

def build_candidate_models() -> dict[str, Any]:
    return {
        "ridge": Pipeline([("scaler",StandardScaler()), ("model",Ridge(alpha=1.0))]),
        "random_forest": RandomForestRegressor(n_estimators=200, max_depth=20, min_samples_leaf=20, random_state=42, n_jobs=-1)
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
        results[name] = compute_regression_metrics(y_test, preds)

    return results

def evaluate_duration_models(df: pd.DataFrame) -> dict[str, dict[str, dict[str, float]]]:
    X = df[list(FEATURE_COLUMNS)]
    y = df[TARGET_COLUMN]
    groups = df[GROUP_COLUMN]

    random_splitter = ShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    group_splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)

    rand_train_idx, rand_test_idx = next(random_splitter.split(X, y))
    grp_train_idx, grp_test_idx = next(group_splitter.split(X, y, groups=groups))

    random_80_20 = evaluate_on_split(X, y, rand_train_idx, rand_test_idx)
    group_by_game = evaluate_on_split(X, y, grp_train_idx, grp_test_idx)

    return {
        "random_80_20":random_80_20,
        "group_by_game": group_by_game
    }