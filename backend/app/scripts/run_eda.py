import asyncio
from app.core.database import AsyncSessionLocal
from app.services.eda_service import load_games_dataframe, load_plays_dataframe, compute_distributions, build_distribution_figures
from pathlib import Path

REPORTS_DIR = Path(__file__).resolve().parents[1] / "bgg_cache" / "eda_reports"

async def main() -> None:
    async with AsyncSessionLocal() as session:
        df_games = await load_games_dataframe(session)

    df_plays = load_plays_dataframe()

    dist_stats = compute_distributions(df_games)
    for col, vals in dist_stats.items():
        print(f"{col:<22}, średnia = {vals["mean"]:.2f}, mediana = {vals["median"]:.2f}, minimum = {vals["min"]:.2f}, maksimum = {vals["max"]:.2f}, wskaźnik skośności = {vals["skew"]:.2f}")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    figures = build_distribution_figures(df_games)
    for name, fig in figures.items():
        file_path = REPORTS_DIR / f"{name}.html"
        fig.write_html(file_path, include_plotlyjs="cdn")

    print("WYKRESY HTML EDA")
    print(REPORTS_DIR)

    print("WYMIARY TABEL")
    print("DF GAMES")
    print(df_games.shape)
    print("DF PLAYS")
    print(df_plays.shape)
    print("TYPY KOLUMN DF GAMES")
    print(df_games.dtypes)
    print("PODGLĄD 3 PIERWSZYCH GIER")
    print(df_games[["title", "weight", "shelf_of_shame_index", "is_kickstarter"]].head(3))
    print("PUSTE WARTOSCI W KOLUMNACH")
    print(df_games[["weight", "optimal_playtime", "shelf_of_shame_index"]].isna().sum())

if __name__ == "__main__":
    asyncio.run(main())