from pathlib import Path
import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.game import Game, GameCopy
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from scipy.stats import spearmanr, mannwhitneyu
from collections import Counter
from itertools import chain, combinations
from sklearn.preprocessing import MultiLabelBinarizer

PLAY_CSV_PATH = Path(__file__).resolve().parents[1] / "bgg_cache" / "bgg_plays" / "training_plays.csv"
DECIMAL_COLUMNS = ("weight", "bayes_avg", "average", "stddev", "shelf_of_shame_index")
DISTRIBUTION_COLUMNS = ("optimal_playtime", "weight", "min_player", "max_player", "optimal_player", "min_age", "community_min_age", "bayes_avg", "average", "owned", "users_rated")
CORRELATION_COLUMNS = ("weight", "optimal_playtime", "year_published", "average", "bayes_avg", "owned", "users_rated", "wishing", "wanting", "trading", "numcomments", "numweights", "shelf_of_shame_index")

async def load_games_dataframe(session: AsyncSession) -> pd.DataFrame:
    stmt = select(Game).where(Game.deleted_at.is_(None)).options(selectinload(Game.mechanics), selectinload(Game.categories))
    result = await session.execute(stmt)
    games = result.scalars().all()

    rows = []
    for g in games:
        rows.append({
            "id": str(g.id),
            "bgg_id": int(g.bgg_id),
            "title": str(g.title),
            "is_expansion": bool(g.is_expansion),
            "year_published": int(g.year_published) if g.year_published is not None else None,
            "min_player": int(g.min_player) if g.min_player is not None else None,
            "max_player": int(g.max_player) if g.max_player is not None else None,
            "optimal_player": int(g.optimal_player) if g.optimal_player is not None else None,
            "min_age": int(g.min_age) if g.min_age is not None else None,
            "community_min_age": int(g.community_min_age) if g.community_min_age is not None else None,
            "min_playtime": int(g.min_playtime) if g.min_playtime is not None else None,
            "max_playtime": int(g.max_playtime) if g.max_playtime is not None else None,
            "optimal_playtime": int(g.optimal_playtime) if g.optimal_playtime is not None else None,
            "owned": int(g.owned) if g.owned is not None else None,
            "users_rated": int(g.users_rated) if g.users_rated is not None else None,
            "wishing": int(g.wishing) if g.wishing is not None else None,
            "wanting": int(g.wanting) if g.wanting is not None else None,
            "trading": int(g.trading) if g.trading is not None else None,
            "numcomments": int(g.numcomments) if g.numcomments is not None else None,
            "numweights": int(g.numweights) if g.numweights is not None else None,
            "is_kickstarter": bool(g.is_kickstarter),
            "weight": g.weight,
            "bayes_avg": g.bayes_avg,
            "average": g.average,
            "stddev": g.stddev,
            "shelf_of_shame_index": g.shelf_of_shame_index,
            "mechanics": [m.name for m in g.mechanics],
            "mechanic_groups": [m.group_name for m in g.mechanics if m.group_name],
            "categories": [c.name for c in g.categories],
        })

    df = pd.DataFrame(rows)

    for col in DECIMAL_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df

def load_plays_dataframe(csv_path: Path = PLAY_CSV_PATH) -> pd.DataFrame:
    if not csv_path.exists(): raise FileNotFoundError(f"Brak pliku: {csv_path}")
    result = pd.read_csv(csv_path)
    return result

def compute_distributions(df_games: pd.DataFrame) -> dict[str, dict[str, float]]:
    df_clean = df_games[(df_games["users_rated"] >= 30) & (df_games["owned"] >= 30) & (df_games["weight"] > 0)]
    stats = {}
    for col in DISTRIBUTION_COLUMNS:
        series = df_clean[col].dropna()
        if series.empty: continue
        else:
            stats[col] = {
                "mean":round(float(series.mean()), 4),
                "median":round(float(series.median()), 4),
                "g25":round(float(series.quantile(0.25)), 4),
                "g75":round(float(series.quantile(0.75)), 4),
                "std":round(float(series.std()), 4),
                "min":round(float(series.min()), 4),
                "max":round(float(series.max()), 4),
                "skew":round(float(series.skew()), 4),
            }
    return stats

def build_distribution_figures(df_games: pd.DataFrame) -> dict[str, go.Figure]:
    df_clean = df_games[(df_games["users_rated"] >= 30) & (df_games["owned"] >= 30) & (df_games["weight"] > 0)]
    playtime_hist = px.histogram(df_clean, x="optimal_playtime", nbins=50, title="Histogram długości gry", labels={"optimal_playtime": "Czas gry z pudełka (min)"})
    playtime_hist.update_layout(yaxis_title="Liczba gier")

    log_playtime = np.log1p(df_clean["optimal_playtime"].dropna())
    playtime_log_hist = px.histogram(x=log_playtime, nbins=50, title="Histogram długości gry po transformacji logarytmicznej", labels={"x": "ln(1 + czas gry)"})
    playtime_log_hist.update_layout(yaxis_title="Liczba gier")

    player_counts = df_clean["optimal_player"].dropna().astype(int).value_counts().sort_index()
    players_bar = px.bar(x=player_counts.index.astype(str), y=player_counts.values, text=player_counts.values, title="Rozkład optymalnej ilości graczy", labels={"x": "Optymalna liczba graczy", "y":"Liczba gier"})
    players_bar.update_traces(textposition="outside")

    age_counts = df_clean["community_min_age"].dropna().astype(int).value_counts().sort_index()
    age_bar = px.bar(x=age_counts.index.astype(str), y=age_counts.values, text=age_counts.values, title="wiek wg społeczności BGG", labels={"x": "Optymalny wiek graczy", "y": "Liczba gier"})
    age_bar.update_traces(textposition="outside")

    return {"playtime_hist":playtime_hist, "playtime_log_hist":playtime_log_hist, "players_bar":players_bar, "age_bar":age_bar}

def _spearman_summary(x: pd.Series, y: pd.Series) -> dict[str, float]:
    res = spearmanr(x, y, nan_policy="omit")
    return {
        "correlation": round(float(res.statistic), 4),
        "p_value": round(float(res.pvalue), 6),
    }

def compute_correlations(df_games: pd.DataFrame) -> dict[str, object]:
    df_clean = df_games[(df_games["users_rated"] >= 30) & (df_games["owned"] >= 30) & (df_games["weight"] > 0)]
    numbers = df_clean[list(CORRELATION_COLUMNS)]
    pearson = numbers.corr(method="pearson").round(4).to_dict()
    spearman = numbers.corr(method="spearman").round(4).to_dict()

    df_modern = df_clean[df_clean["year_published"] >= 1990]
    weight_to_bayes_avg = _spearman_summary(df_clean["weight"], df_clean["bayes_avg"])
    weight_to_avg = _spearman_summary(df_clean["weight"], df_clean["average"])
    year_to_bayes_avg = _spearman_summary(df_modern["year_published"], df_modern["bayes_avg"])

    return {
        "pearson": pearson,
        "spearman": spearman,
        "weight_to_bayes_avg": weight_to_bayes_avg,
        "weight_to_avg": weight_to_avg,
        "year_to_bayes_avg": year_to_bayes_avg,
    }

def build_correlation_figures(df_games: pd.DataFrame) -> dict[str, go.Figure]:
    df_clean = df_games[(df_games["users_rated"] >= 30) & (df_games["owned"] >= 30) & (df_games["weight"] > 0)]
    heatmap = px.imshow(df_clean[list(CORRELATION_COLUMNS)].corr(method="spearman").round(2), text_auto=True, color_continuous_scale="RdBu_r", zmin=-1, zmax=1, aspect="auto", title="Macierz korelacji Spearmana (cechy gier BGG)").update_layout(height=750)
    weight_vs_rating_scatter = px.scatter(df_clean, x="weight", y="bayes_avg", hover_name="title", color="is_kickstarter", opacity=0.6, title="Złożoność gry a ocena Bayesowska", labels={"weight": "Poziom trudności gry", "bayes_avg":"Średnia bayesowska gry", "is_kickstarter":"Czy gra jest crowdfundingowa"})
    clean = df_clean[["weight", "bayes_avg"]].dropna()
    a, b = np.polyfit(clean["weight"], clean["bayes_avg"], 1)
    x_line = np.array([clean["weight"].min(), clean["weight"].max()])
    y_line = a * x_line + b
    weight_vs_rating_scatter.add_trace(go.Scatter(x=x_line, y=y_line, mode="lines", name="Trend liniowy", line=dict(color="black", width=2)))
    df_modern = df_clean[df_clean["year_published"] >= 1990]
    year_vs_rating_scatter = px.scatter(df_modern, x="year_published", y="bayes_avg", hover_name="title", opacity=0.6, color="is_kickstarter", title="Rok wydania (>= 1990) a ocena Bayesowska", labels={"year_published":"Rok wydania", "bayes_avg":"Ocena Bayesowska (BGG)", "is_kickstarter":"Kickstarter"})
    clean_year = df_modern[["year_published", "bayes_avg"]].dropna()
    a_year, b_year = np.polyfit(clean_year["year_published"], clean_year["bayes_avg"], 1)
    x_year = np.array([clean_year["year_published"].min(), clean_year["year_published"].max()])
    y_year = a_year * x_year + b_year
    year_vs_rating_scatter.add_trace(go.Scatter(x=x_year, y=y_year, mode="lines", name="Trend liniowy", line=dict(color="black", width=2)))

    return {
        "correlation_heatmap":heatmap,
        "weight_vs_rating_scatter":weight_vs_rating_scatter,
        "year_vs_rating_scatter":year_vs_rating_scatter,
    }

def _top_pairs(series: pd.Series, limit: int) -> list[dict[str, object]]:
    pair_counts = Counter()
    results =[]
    for items in series:
        if not items: continue
        clean_items = sorted(set(items))
        pair_counts.update(combinations(clean_items, 2))

    for (a, b), count in pair_counts.most_common(limit):
        results.append({"pair":f"{a} + {b}", "count":int(count)})

    return results

def _top_items(series: pd.Series, limit: int) -> list[dict[str, object]]:
    item_counts = Counter()
    results = []
    for items in series:
        if not items: continue
        item_counts.update(set(items))

    for name, count in item_counts.most_common(limit):
        results.append({"name": name, "count": count})

    return results

def compute_cooccurrence(df_games: pd.DataFrame, top_n: int = 25, top_pairs: int= 20) -> dict[str, list[dict[str, object]]]:
    return {
        "top_mechanics": _top_items(df_games["mechanics"], top_n),
        "top_mechanic_groups": _top_items(df_games["mechanic_groups"], top_n),
        "top_categories": _top_items(df_games["categories"], top_n),
        "top_mechanic_pairs": _top_pairs(df_games["mechanics"], top_pairs),
        "top_categories_pairs": _top_pairs(df_games["categories"], top_pairs),
    }

def build_cooccurrence_figures(df_games: pd.DataFrame, top_n: int = 15) -> dict[str, go.Figure]:
    cooc_data = compute_cooccurrence(df_games, top_n=top_n)
    top_mechanics_df = pd.DataFrame(cooc_data["top_mechanics"])
    top_mechanics_bar = px.bar(
        top_mechanics_df,
        x=top_mechanics_df["count"],
        y=top_mechanics_df["name"],
        text="count",
        orientation="h",
        title=f"Najpopularniejsze mechaniki (Top {top_n})",
        labels={"count": "Liczba gier", "name": "Mechanika"},
    ).update_yaxes(autorange="reversed").update_traces(textposition="outside")

    top_mechanic_groups_df = pd.DataFrame(cooc_data["top_mechanic_groups"])
    top_mechanic_groups_bar = px.bar(
        top_mechanic_groups_df,
        x=top_mechanic_groups_df["count"],
        y=top_mechanic_groups_df["name"],
        text="count",
        orientation="h",
        title="Rodziny mechanik w bazie (Koło Mechanik BGG)",
        labels={"count": "Liczba gier", "name": "Rodzina mechanik"},
    ).update_yaxes(autorange="reversed").update_traces(textposition="outside")

    top_categories_df = pd.DataFrame(cooc_data["top_categories"])
    top_categories_bar = px.bar(
        top_categories_df,
        x=top_categories_df["count"],
        y=top_categories_df["name"],
        text="count",
        orientation="h",
        title=f"Najpopularniejsze kategorie (Top {top_n})",
        labels={"count": "Liczba gier", "name": "Kategoria"},
    ).update_yaxes(autorange="reversed").update_traces(textposition="outside")

    top_mechanic_pairs_df = pd.DataFrame(cooc_data["top_mechanic_pairs"])
    top_mechanic_pairs_bar = px.bar(
        top_mechanic_pairs_df,
        x=top_mechanic_pairs_df["count"],
        y=top_mechanic_pairs_df["pair"],
        text="count",
        orientation="h",
        title=f"Najczęściej współwystępujące pary mechanik (Top {len(top_mechanic_pairs_df)})",
        labels={"count": "Liczba wspólnych gier", "pair": "Para mechanik"},
    ).update_yaxes(autorange="reversed").update_traces(textposition="outside").update_layout(height=650)

    top_categories_pairs_df = pd.DataFrame(cooc_data["top_categories_pairs"])
    top_categories_pairs_bar = px.bar(
        top_categories_pairs_df,
        x=top_categories_pairs_df["count"],
        y=top_categories_pairs_df["pair"],
        text="count",
        orientation="h",
        title=f"Najczęściej współwystępujące pary kategorii (Top {len(top_categories_pairs_df)})",
        labels={"count": "Liczba wspólnych gier", "pair": "Para kategorii"},
    ).update_yaxes(autorange="reversed").update_traces(textposition="outside").update_layout(height=650)

    mlb = MultiLabelBinarizer()
    matrix = mlb.fit_transform(df_games["mechanics"])
    df_mlb = pd.DataFrame(matrix, columns=mlb.classes_)
    top_cols = df_mlb.sum().nlargest(top_n).index.tolist()
    df_top = df_mlb[top_cols]

    cooc = df_top.T @ df_top

    arr = cooc.to_numpy().copy()
    np.fill_diagonal(arr, 0)
    cooc_clean = pd.DataFrame(arr, index=cooc.index, columns=cooc.columns)
    mechanics_cooccurrence_heatmap = px.imshow(cooc_clean, text_auto=True, color_continuous_scale="Reds", aspect="auto", title=f"Macierz współwystępowania mechanik (Top {top_n})").update_layout(height=750)

    return {
        "top_mechanics_bar": top_mechanics_bar,
        "top_mechanic_groups_bar": top_mechanic_groups_bar,
        "top_categories_bar": top_categories_bar,
        "top_mechanic_pairs_bar": top_mechanic_pairs_bar,
        "top_categories_pairs_bar": top_categories_pairs_bar,
        "mechanics_cooccurrence_heatmap": mechanics_cooccurrence_heatmap,
    }

def compute_shelf_of_shame(df_games: pd.DataFrame) -> dict[str, object]:
    df = df_games[(df_games["owned"] >= 30) & (df_games["users_rated"] >= 10) & (df_games["weight"] > 0) & (df_games["optimal_playtime"] >= 0)].copy()
    df["unplayed_copies"] = (df["owned"] - df["users_rated"]).clip(lower=0)
    ranking_cols = ["title", "year_published", "owned", "users_rated", "unplayed_copies", "shelf_of_shame_index", "weight", "is_kickstarter"]

    top_unplayed_copies = df[ranking_cols].sort_values("unplayed_copies", ascending=False).head(30).to_dict(orient="records")

    popular_df = df[df["owned"] >= 5000]

    top_sos_index = popular_df[ranking_cols].sort_values("shelf_of_shame_index", ascending=False).head(30).to_dict(orient="records")

    # (1.0, 1.5, "Bardzo lekkie / Imprezowe (1.0 - 1.5)"),
    #         (1.5, 2.0, "Lekkie / Rodzinne (1.5 - 2.0)"),
    #         (2.0, 2.55, "Wprowadzające / Gateway (2.0 - 2.55)"),
    #         (2.55, 3.15, "Średnie Euro (2.55 - 3.15)"),
    #         (3.15, 3.8, "Średnio-ciężkie (3.15 - 3.8)"),
    #         (3.8, 4.2, "Ciężkie (3.8 - 4.2)"),
    #         (4.2, 5.01, "Eksperckie / Mózgożery (4.2 - 5.0)"

    df["weight_bucket"] = pd.cut(df["weight"], [0, 1.5, 2.0, 2.55, 3.15, 3.8, 4.2, 5.1], labels=["Bardzo lekkie (<1.5)", "Lekkie (1.5-2.0)", "Wprowadzające (2.0-2.55)", "Średnie Euro (2.55-3.15)", "Średnio-ciężkie (3.15-3.8)", "Ciężkie (3.8-4.2)", "Eksperckie (4.2-5.0)"])

    by_weight_bucket = df.groupby("weight_bucket", observed=False)["shelf_of_shame_index"].agg(["count", "mean", "median"]).reset_index().to_dict(orient="records")

    df["playtime_bucket"] = pd.cut(df["optimal_playtime"], [-1, 30, 60, 120, 240, 10000], labels=["<=30 min", "31-60 min", "61-120 min", "121-240 min", ">240 min"])
    by_playtime_bucket = df.groupby("playtime_bucket", observed=False)["shelf_of_shame_index"].agg(["count", "mean", "median"]).reset_index().to_dict(orient="records")

    kickstarter_stats = df.groupby("is_kickstarter")["shelf_of_shame_index"].agg(["count", "mean", "median"]).reset_index().to_dict(orient="records")
    ks_sos = df[df["is_kickstarter"] == True]["shelf_of_shame_index"].dropna()
    retail_sos = df[df["is_kickstarter"] == False]["shelf_of_shame_index"].dropna()
    u_stats, p_value = mannwhitneyu(ks_sos, retail_sos, alternative="two-sided")
    u_stats = float(round(u_stats, 2))
    p_value = float(round(p_value, 6))

    by_mechanic_group = (
        df[["mechanic_groups", "shelf_of_shame_index"]]
        .explode("mechanic_groups")
        .dropna(subset=["mechanic_groups"])
        .groupby("mechanic_groups", observed=False)["shelf_of_shame_index"]
        .agg(["count", "mean", "median"])
        .round(4)
        .sort_values("median", ascending=False)
        .reset_index()
        .to_dict(orient="records")
    )

    return {
        "top_unplayed_copies": top_unplayed_copies,
        "top_sos_index": top_sos_index,
        "by_weight_bucket": by_weight_bucket,
        "by_playtime_bucket": by_playtime_bucket,
        "by_mechanic_group": by_mechanic_group,
        "kickstarter_stats": kickstarter_stats,
        "kickstarter_mannwhitney": {"u_statistic": u_stats, "p_value": p_value, "is_significant": p_value < 0.05},
    }

def build_shelf_of_shame_figures(df_games: pd.DataFrame) -> dict[str, go.Figure]:
    df = df_games[(df_games["owned"] >= 30) & (df_games["users_rated"] >= 10) & (df_games["weight"] > 0) & (df_games["optimal_playtime"] >= 0)].copy()
    weight_labels = [
        "Bardzo lekkie (<1.5)",
        "Lekkie (1.5-2.0)",
        "Wprowadzające (2.0-2.55)",
        "Średnie Euro (2.55-3.15)",
        "Średnio-ciężkie (3.15-3.8)",
        "Ciężkie (3.8-4.2)",
        "Eksperckie (4.2-5.0)",
    ]
    playtime_labels = ["<=30 min", "31-60 min", "61-120 min", "121-240 min", ">240 min"]

    df["weight_bucket"] = pd.cut(df["weight"], [0, 1.5, 2.0, 2.55, 3.15, 3.8, 4.2, 5.1], labels=weight_labels)
    df["playtime_bucket"] = pd.cut(df["optimal_playtime"], [-1, 30, 60, 120, 240, 10000], labels=playtime_labels)

    sos_by_weight_box = px.box(
        df,
        x="weight_bucket",
        y="shelf_of_shame_index",
        color="weight_bucket",
        category_orders={"weight_bucket": weight_labels},
        points="outliers",
        title="Rozkład Półki Wstydu (SoS) w zależności od ciężkości gry",
        labels={"weight_bucket": "Poziom ciężkości (Weight)", "shelf_of_shame_index": "Indeks Półki Wstydu (SoS)"},
    ).update_layout(showlegend=False, height=700)
    sos_by_playtime_box = px.box(
        df,
        x="playtime_bucket",
        y="shelf_of_shame_index",
        color="playtime_bucket",
        category_orders={"playtime_bucket": playtime_labels},
        points="outliers",
        title="Rozkład Półki Wstydu (SoS) w zależności od czasu gry",
        labels={"playtime_bucket": "Przedział czasu rozgrywki", "shelf_of_shame_index": "Indeks Półki Wstydu (SoS)"},
    ).update_layout(showlegend=False, height=700)
    sos_by_kickstarter_box = px.box(df, x="is_kickstarter", y="shelf_of_shame_index", color="is_kickstarter", points="outliers", title="Półka Wstydu: gry z Kickstartera vs wydania sklepowe", labels={"is_kickstarter":"Wydanie z Kickstartera", "shelf_of_shame_index":"Indeks Półki Wstydu (SoS)"}).update_layout(showlegend=False, height=700)

    return {
        "sos_by_weight_box" : sos_by_weight_box,
        "sos_by_playtime_box" : sos_by_playtime_box,
        "sos_by_kickstarter_box" : sos_by_kickstarter_box,
    }

def _aggregate_plays(df: pd.DataFrame, group_by: str | list[str]) -> list[dict[str, object]]:
    return (
        df.groupby(group_by, observed=False)
        .agg(
            plays_count=("real_length", "count"),
            mean_real_length=("real_length", "mean"),
            median_real_length=("real_length", "median"),
            mean_paralysis=("paralysis_ratio", "mean"),
            median_paralysis=("paralysis_ratio", "median"),
        )
        .round(3)
        .reset_index()
        .to_dict(orient="records")
    )

def _mannwhitney_summary(group_a: pd.Series, group_b: pd.Series) -> dict[str, object]:
    u_stats, p_value = mannwhitneyu(group_a.dropna(), group_b.dropna(), alternative="two-sided")
    u_stats = float(round(u_stats, 2))
    p_value = float(round(p_value, 6))
    return {"u_statistic": u_stats, "p_value": p_value, "is_significant": p_value < 0.05}

def compute_plays_eda(df_plays: pd.DataFrame) -> dict[str, object]:
    df = df_plays.copy()
    df["has_new_players"] = df["new_players_ratio"] > 0
    df["weight_bucket"] = pd.cut(df["weight"], [0, 1.5, 2.0, 2.55, 3.15, 3.8, 4.2, 5.1],
                                 labels=["Bardzo lekkie (<1.5)", "Lekkie (1.5-2.0)", "Wprowadzające (2.0-2.55)",
                                         "Średnie Euro (2.55-3.15)", "Średnio-ciężkie (3.15-3.8)", "Ciężkie (3.8-4.2)",
                                         "Eksperckie (4.2-5.0)"])
    df["is_weekend"] = pd.to_datetime(df["date"]).dt.dayofweek >= 5

    by_online = _aggregate_plays(df, ["is_online"])
    by_new_players = _aggregate_plays(df, ["has_new_players"])
    by_players_count = _aggregate_plays(df[(df["players_count"] >= 1) & (df["players_count"] <= 6)], ["players_count"])
    by_weight_bucket = _aggregate_plays(df, ["weight_bucket"])
    by_text_and_new = _aggregate_plays(df, ["text_heaviness", "has_new_players"])
    by_weekend = _aggregate_plays(df, ["is_weekend"])
    by_game = sorted(_aggregate_plays(df, ["game_title", "weight", "base_time"]), key=lambda row: row["median_paralysis"], reverse=True)
    top_locations = df["location"].dropna().value_counts().head(10).to_dict()

    online_mannwhitney = _mannwhitney_summary(
        df[df["is_online"] == True]["paralysis_ratio"],
        df[df["is_online"] == False]["paralysis_ratio"],
    )
    new_players_mannwhitney = _mannwhitney_summary(
        df[df["has_new_players"] == True]["paralysis_ratio"],
        df[df["has_new_players"] == False]["paralysis_ratio"],
    )

    players_rho, players_p = spearmanr(df["players_count"], df["paralysis_ratio"])
    players_vs_paralysis = {"rho": round(float(players_rho), 4), "p_value": round(float(players_p), 6), "is_significant": bool(players_p < 0.05)}

    weight_rho, weight_p = spearmanr(df["weight"], df["paralysis_ratio"])
    weight_vs_paralysis = {"rho": round(float(weight_rho), 4), "p_value": round(float(weight_p), 6), "is_significant": bool(weight_p < 0.05)}

    return {
        "total_plays" : int(len(df)),
        "unique_games" : int(df["bgg_id"].nunique()),
        "mean_paralysis_ratio" : round(float(df["paralysis_ratio"].mean()), 3),
        "median_paralysis_ratio" : round(float(df["paralysis_ratio"].median()), 3),
        "by_online": by_online,
        "by_new_players" : by_new_players,
        "by_players_count" : by_players_count,
        "by_weight_bucket" : by_weight_bucket,
        "by_text_and_new" : by_text_and_new,
        "by_weekend" : by_weekend,
        "by_game" : by_game,
        "top_locations" : top_locations,
        "statistical_tests" : {"online_mannwhitney" : online_mannwhitney, "new_players_mannwhitney" : new_players_mannwhitney, "players_vs_paralysis": players_vs_paralysis, "weight_vs_paralysis" : weight_vs_paralysis}
    }

async def compute_pub_inventory_eda(session: AsyncSession, df_games: pd.DataFrame) -> dict[str, object]:
    result = await session.execute(
        select(GameCopy.game_id, GameCopy.game_status).where(GameCopy.deleted_at.is_(None))
    )
    rows = result.all()
    df_copies = pd.DataFrame([{"game_id": str(r.game_id), "game_status": r.game_status} for r in rows])

    all_shelf_ids = set(df_copies["game_id"])
    available_ids = set(df_copies[df_copies["game_status"] == "available"]["game_id"])
    game_id_str = df_games["id"].astype(str)

    shelf_games = df_games[game_id_str.isin(all_shelf_ids)].copy()
    weight_bins = [0, 1.5, 2.0, 2.55, 3.15, 3.8, 4.2, 5.1]
    weight_labels = [
        "Bardzo lekkie (<1.5)",
        "Lekkie (1.5-2.0)",
        "Wprowadzające (2.0-2.55)",
        "Średnie Euro (2.55-3.15)",
        "Średnio-ciężkie (3.15-3.8)",
        "Ciężkie (3.8-4.2)",
        "Eksperckie (4.2-5.0)",
    ]
    shelf_games["weight_bucket"] = pd.cut(shelf_games["weight"], weight_bins, labels=weight_labels)
    catalog_buckets = pd.cut(df_games["weight"], weight_bins, labels=weight_labels)

    shelf_dist = shelf_games["weight_bucket"].value_counts(normalize=True).mul(100).round(2)
    catalog_dist = catalog_buckets.value_counts(normalize=True).mul(100).round(2)
    weight_comparison = [
        {
            "weight_bucket": label,
            "shelf_count": int((shelf_games["weight_bucket"] == label).sum()),
            "shelf_pct": float(shelf_dist.get(label, 0.0)),
            "catalog_pct": float(catalog_dist.get(label, 0.0)),
        }
        for label in weight_labels
    ]

    return {
        "total_copies": int(len(df_copies)),
        "unique_games_on_shelf": int(df_copies["game_id"].nunique()),
        "available_unique_games": int(game_id_str.isin(available_ids).sum()),
        "by_status": {str(k): int(v) for k, v in df_copies["game_status"].value_counts().items()},
        "shelf_weight_mean": round(float(shelf_games["weight"].mean()), 3),
        "shelf_weight_median": round(float(shelf_games["weight"].median()), 3),
        "catalog_weight_mean": round(float(df_games["weight"].mean()), 3),
        "catalog_weight_median": round(float(df_games["weight"].median()), 3),
        "weight_comparison": weight_comparison,
    }

def build_plays_figures(df_plays: pd.DataFrame) -> dict[str, go.Figure]:
    df = df_plays.copy()
    df["play_mode"] = df["is_online"].map({False:"Stół fizyczny (offline)", True:"Online (BGA itp.)"})
    df["player_experience"] = (df["new_players_ratio"] > 0).map({False:"Sami wyjadacze", True:"Z nowym graczem"})
    pts = False if len(df) > 30000 else "outliers"

    plays_online_vs_offline_box = px.box(df, x="play_mode", y="paralysis_ratio", color="play_mode", category_orders={"play_mode": ["Stół fizyczny (offline)", "Online (BGA itp.)"]}, points=pts, title="Stosunek czasu gry do pudełka (Paralysis Ratio): Stół fizyczny vs Online", labels={"play_mode":"Tryb rozgrywki", "paralysis_ratio":"Stosunek czasu realnego do pudełka"}).update_layout(showlegend=False, height=700).update_yaxes(range=[0, 3.0]).add_hline(y=1.0, line_dash="dash", line_color="red", annotation_text="Czas z pudełka (1.0x)")

    df_1_6 = df[(df["players_count"] >= 1) & (df["players_count"] <= 6)].copy()
    df_1_6["players_count"] = df_1_6["players_count"].astype(str)
    plays_by_players_count_box = px.box(df_1_6, x="players_count", y="paralysis_ratio", color="players_count", category_orders={"players_count":["1", "2", "3", "4", "5", "6"]}, points=pts, title="Wydłużenie czasu partii względem pudełka w zależności od liczby graczy", labels={"players_count":"Liczba graczy przy stole", "paralysis_ratio":"Stosunek czasu realnego do pudełka"}).update_layout(showlegend=False, height=700).update_yaxes(range=[0, 3.0]).add_hline(y=1.0, line_dash="dash", line_color="red", annotation_text="Czas z pudełka (1.0x)")

    plays_text_and_new_players_box = px.box(df, x="text_heaviness", y="paralysis_ratio", color="player_experience", category_orders={"text_heaviness" : [1, 2, 3, 4, 5], "player_experience": ["Sami wyjadacze", "Z nowym graczem"]}, points=pts, title="Wpływ ilości tekstu na komponentach i nowych graczy na czas partii", labels={"text_heaviness" : "Poziom tekstu w grze (1-5)", "paralysis_ratio" : "Stosunek czasu realnego do pudełka", "player_experience" : "Skład stołu"}).update_layout(height=650).update_yaxes(range=[0, 3.2]).add_hline(y=1.0, line_dash="dash", line_color="red", annotation_text="Czas z pudełka (1.0x)")

    game_summary_df = df.groupby("game_title").agg(median_paralysis=("paralysis_ratio", "median")).round(2).sort_values("median_paralysis", ascending=False).reset_index()
    total_games = len(game_summary_df)
    if total_games > 30:
        game_plot_df = pd.concat([game_summary_df.head(15), game_summary_df.tail(15)])
        game_bar_title = f"Mediana czasu względem pudełka (Top 15 najdłuższych i najszybszych z {total_games} gier)"
    else:
        game_plot_df = game_summary_df
        game_bar_title = f"Mediana czasu rozgrywki względem pudełka ({total_games} analizowanych gier)"
    plays_by_game_bar = px.bar(game_plot_df, x="median_paralysis", y="game_title", orientation="h", text="median_paralysis", title=game_bar_title, labels={"median_paralysis" :"Mediana stosunku czasu realnego do pudełka", "game_title":"Gra planszowa"}).update_yaxes(autorange="reversed").update_traces(texttemplate="%{x:.2f}x", textposition="outside").update_layout(height=850).add_vline(x=1.0, line_dash="dash", line_color="red", annotation_text="Czas pudełkowy (1.0x)", annotation_position="bottom right")

    return {
        "plays_online_vs_offline_box": plays_online_vs_offline_box,
        "plays_by_players_count_box": plays_by_players_count_box,
        "plays_text_and_new_players_box": plays_text_and_new_players_box,
        "plays_by_game_bar": plays_by_game_bar,
    }