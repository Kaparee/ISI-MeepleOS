from pathlib import Path
import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models.game import Game
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from scipy.stats import spearmanr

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
            "year_published": int(g.year_published),
            "min_player": int(g.min_player),
            "max_player": int(g.max_player),
            "optimal_player": int(g.optimal_player),
            "min_age": int(g.min_age),
            "community_min_age": int(g.community_min_age),
            "min_playtime": int(g.min_playtime),
            "max_playtime": int(g.max_playtime),
            "optimal_playtime": int(g.optimal_playtime),
            "owned": int(g.owned),
            "users_rated": int(g.users_rated),
            "wishing": int(g.wishing),
            "wanting": int(g.wanting),
            "trading": int(g.trading),
            "numcomments": int(g.numcomments),
            "numweights": int(g.numweights),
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
    stats = {}
    for col in DISTRIBUTION_COLUMNS:
        series = df_games[col].dropna()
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
    playtime_hist = px.histogram(df_games, x="optimal_playtime", nbins=50, title="Histogram długości gry", labels={"optimal_playtime": "Czas gry z pudełka (min)"})
    playtime_hist.update_layout(yaxis_title="Liczba gier")

    log_playtime = np.log1p(df_games["optimal_playtime"].dropna())
    playtime_log_hist = px.histogram(x=log_playtime, nbins=50, title="Histogram długości gry po transformacji logarytmicznej", labels={"x": "ln(1 + czas gry)"})
    playtime_log_hist.update_layout(yaxis_title="Liczba gier")

    player_counts = df_games["optimal_player"].dropna().value_counts().sort_index()
    players_bar = px.bar(x=player_counts.index.astype(str), y=player_counts.values, text=player_counts.values, title="Rozkład optymalnej ilości graczy", labels={"x": "Optymalna liczba graczy", "y":"Liczba gier"})
    players_bar.update_traces(textposition="outside")

    age_counts = df_games["community_min_age"].dropna().value_counts().sort_index()
    age_bar = px.bar(x=age_counts.index.astype(str), y=age_counts.values, text=age_counts.values, title="Rozkład optymalnego wieku graczy", labels={"x": "Optymalny wiek graczy", "y": "Liczba gier"})
    age_bar.update_traces(textposition="outside")

    return {"playtime_hist":playtime_hist, "playtime_log_hist":playtime_log_hist, "players_bar":players_bar, "age_bar":age_bar}

def _spearman_summary(x: pd.Series, y: pd.Series) -> dict[str, float]:
    res = spearmanr(x, y, nan_policy="omit")
    return {
        "correlation": round(float(res.statistic), 4),
        "p_value": round(float(res.pvalue), 6),
    }


def compute_correlations(df_games: pd.DataFrame) -> dict[str, object]:
    numbers = df_games[list(CORRELATION_COLUMNS)]
    pearson = numbers.corr(method="pearson").round(4).to_dict()
    spearman = numbers.corr(method="spearman").round(4).to_dict()

    df_modern = df_games[df_games["year_published"] >= 1990]
    weight_to_bayes_avg = _spearman_summary(df_games["weight"], df_games["bayes_avg"])
    weight_to_avg = _spearman_summary(df_games["weight"], df_games["average"])
    year_to_bayes_avg = _spearman_summary(df_modern["year_published"], df_modern["bayes_avg"])

    return {
        "pearson": pearson,
        "spearman": spearman,
        "weight_to_bayes_avg": weight_to_bayes_avg,
        "weight_to_avg": weight_to_avg,
        "year_to_bayes_avg": year_to_bayes_avg,
    }

def build_correlation_figures(df_games: pd.DataFrame) -> dict[str, go.Figure]:
    heatmap = px.imshow(df_games[list(CORRELATION_COLUMNS)].corr(method="spearman").round(2), text_auto=True, color_continuous_scale="RdBu_r", zmin=-1, zmax=1, aspect="auto", title="Macierz korelacji Spearmana (cechy gier BGG)").update_layout(height=750)
    weight_vs_rating_scatter = px.scatter(df_games, x="weight", y="bayes_avg", hover_name="title", color="is_kickstarter", opacity=0.6, title="Złożoność gry a ocena Bayesowska", labels={"weight": "Poziom trudności gry", "bayes_avg":"Średnia bayesowska gry", "is_kickstarter":"Czy gra jest crowdfundingowa"})
    clean = df_games[["weight", "bayes_avg"]].dropna()
    a, b = np.polyfit(clean["weight"], clean["bayes_avg"], 1)
    x_line = np.array([clean["weight"].min(), clean["weight"].max()])
    y_line = a * x_line + b
    weight_vs_rating_scatter.add_trace(go.Scatter(x=x_line, y=y_line, mode="lines", name="Trend liniowy", line=dict(color="black", width=2)))
    df_modern = df_games[df_games["year_published"] >= 1990]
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
