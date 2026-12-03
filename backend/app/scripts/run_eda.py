import asyncio

import pandas as pd

from app.core.database import AsyncSessionLocal
from app.services.eda_service import *
from pathlib import Path

REPORTS_DIR = Path(__file__).resolve().parents[1] / "bgg_cache" / "eda_reports"
PNG_DIR = REPORTS_DIR / "png"

async def main() -> None:
    async with AsyncSessionLocal() as session:
        df_games = await load_games_dataframe(session)
        pub_eda = await compute_pub_inventory_eda(session, df_games)

    df_plays = load_plays_dataframe()

    dist_stats = compute_distributions(df_games)
    for col, vals in dist_stats.items():
        print(f"{col:<22}\nśrednia = {vals["mean"]:.2f}, mediana = {vals["median"]:.2f}, minimum = {vals["min"]:.2f}, maksimum = {vals["max"]:.2f}, wskaźnik skośności = {vals["skew"]:.2f}")
    print("\n")



    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    PNG_DIR.mkdir(parents=True, exist_ok=True)
    figures = build_distribution_figures(df_games)
    corr_figures = build_correlation_figures(df_games)
    cooc_figures = build_cooccurrence_figures(df_games, 30)
    sos_figures = build_shelf_of_shame_figures(df_games)
    plays_figures = build_plays_figures(df_plays)
    all_figures = figures | corr_figures | cooc_figures | sos_figures | plays_figures
    for name, fig in all_figures.items():
        file_path = REPORTS_DIR / f"{name}.html"
        fig.write_html(file_path, include_plotlyjs="cdn")
        fig.write_image(PNG_DIR / f"{name}.png", width=1400, height=750, scale=2)

    corr_stats = compute_correlations(df_games)
    print(f"weight_to_bayes_avg: {corr_stats["weight_to_bayes_avg"]}")
    print(f"weight_to_avg: {corr_stats["weight_to_avg"]}")
    print(f"year_to_bayes_avg: {corr_stats["year_to_bayes_avg"]}")
    print("\n")

    print("WYKRESY HTML EDA")
    print(REPORTS_DIR)
    print("\n")

    print("WYMIARY TABEL")
    print("DF GAMES")
    print(df_games.shape)
    print("DF PLAYS")
    print(df_plays.shape)
    print("\n")
    print("TYPY KOLUMN DF GAMES")
    print(df_games.dtypes)
    print("\n")
    print("PODGLĄD 3 PIERWSZYCH GIER")
    print(df_games[["title", "weight", "shelf_of_shame_index", "is_kickstarter"]].head(3))
    print("\n")
    print("PUSTE WARTOSCI W KOLUMNACH")
    print(df_games[["weight", "optimal_playtime", "shelf_of_shame_index"]].isna().sum())
    print("\n")

    cooc = compute_cooccurrence(df_games)
    print(f"top_mechanics:\t {cooc["top_mechanics"][:5]}")
    print(f"top_mechanic_groups:\t {cooc["top_mechanic_groups"][:5]}")
    print(f"top_categories:\t {cooc["top_categories"][:5]}")
    print(f"top_mechanic_pairs:\t {cooc["top_mechanic_pairs"][:5]}")
    print(f"top_categories_pairs:\t {cooc["top_categories_pairs"][:5]}")
    print("\n")

    sos = compute_shelf_of_shame(df_games)
    print(f"top_unplayed_copies\t {sos["top_unplayed_copies"]}")
    print(f"top_sos_index\t {sos["top_sos_index"]}")
    print(f"by_weight_bucket\t {sos["by_weight_bucket"]}")
    print(f"by_playtime_bucket\t {sos["by_playtime_bucket"]}")
    print(f"kickstarter_stats\t {sos["kickstarter_stats"]}")
    print(f"kickstarter_mannwhitney\t {sos["kickstarter_mannwhitney"]}")
    print(f"by_mechanic_group\t {sos["by_mechanic_group"]}")
    print("\n")

    print("PUB (GAME COPIES)")
    for key, val in pub_eda.items():
        print(f"{key}: {val}")
    print("\n")

    plays_eda = compute_plays_eda(df_plays)
    for key, val in plays_eda.items():
        print(f"{key}: {val}")

if __name__ == "__main__":
    asyncio.run(main())