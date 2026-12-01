import asyncio
import random
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, Base, engine
from app.models.game import Game, GameCopy

SHELF_ZONES = ("A", "B", "C", "D")
CONDITION_NOTES = {
    "maintenance": "Brak jednego żetonu — w trakcie uzupełniania.",
    "quarantine": "Zalana instrukcja lub uszkodzone pudełko do oceny.",
}


def _pick_status(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.80:
        return "available"
    if roll < 0.92:
        return "rented"
    if roll < 0.97:
        return "maintenance"
    return "quarantine"


async def seed_game_copies(limit_games: int = 250) -> None:
    """Seed sample physical copies in game_copies for cafe shelf availability filtering."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    rng = random.Random(42)

    async with AsyncSessionLocal() as session:
        existing_codes = set((await session.execute(select(GameCopy.copy_code))).scalars().all())
        if existing_codes:
            print(f"[POMINIĘTO] W tabeli game_copies istnieje już {len(existing_codes)} egzemplarzy.")
            return

        result = await session.execute(
            select(Game)
            .where(Game.deleted_at.is_(None), Game.is_expansion.is_(False))
            .order_by(Game.bgg_rank.asc().nulls_last(), Game.users_rated.desc().nulls_last())
            .limit(limit_games)
        )
        games = result.scalars().all()

        status_counts: Counter[str] = Counter()
        copy_seq = 1
        new_copies: list[GameCopy] = []

        for idx, game in enumerate(games):
            copies_for_game = 2 if idx < 30 else 1
            for copy_idx in range(copies_for_game):
                if copy_idx == 0 and idx < 30:
                    # Guarantee at least one available vs rented mix on top titles
                    status = "available"
                else:
                    status = _pick_status(rng)

                zone = SHELF_ZONES[idx % len(SHELF_ZONES)]
                rack = (idx // len(SHELF_ZONES)) % 8 + 1
                copy_code = f"MPL-{copy_seq:04d}"
                copy = GameCopy(
                    game_id=game.id,
                    copy_code=copy_code,
                    nfc_uid=f"NFC-{game.bgg_id}-{copy_idx + 1}",
                    game_status=status,
                    shelf_location=f"{zone}-{rack}",
                    play_count=rng.randint(0, 65),
                    condition_notes=CONDITION_NOTES.get(status),
                )
                new_copies.append(copy)
                status_counts[status] += 1
                copy_seq += 1

        session.add_all(new_copies)
        await session.commit()

        print(f"[SUKCES] Dodano {len(new_copies)} egzemplarzy dla {len(games)} gier:")
        for status, count in status_counts.most_common():
            print(f"  - {status}: {count}")


if __name__ == "__main__":
    asyncio.run(seed_game_copies())
