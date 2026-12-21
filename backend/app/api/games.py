from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.models.game import Game, GameCopy
from app.schemas.game import GameSearchItem, GameSearchResponse, DurationPredictionRequest, DurationPredictionResponse
from app.services.duration_model_service import predict_duration_for_game
import uuid

router = APIRouter(prefix="/games", tags=["Games"])

@router.get("", response_model=GameSearchResponse)
async def list_games(search: str | None= Query(default=None, max_length=200), only_available: bool = False, page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=50), db: AsyncSession = Depends(get_db)):
    stmt = select(Game).where(Game.deleted_at.is_(None))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Game.title.ilike(pattern), Game.polish_title.ilike(pattern)))

    if only_available:
        stmt = stmt.where(Game.copies.any((GameCopy.game_status == "available") & (GameCopy.deleted_at.is_(None))))

    count_stmt = select(func.count()).select_from(stmt.subquery())

    total = int((await db.execute(count_stmt)).scalar_one())
    total_pages = (total + page_size - 1) // page_size

    stmt = stmt.order_by(Game.bgg_rank.asc().nulls_last(), Game.users_rated.desc().nulls_last()).offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(stmt)

    games = result.scalars().all()

    items = []

    if games:
        game_ids = [g.id for g in games]

        copies_stmt = select(GameCopy.game_id, func.count(GameCopy.id)).where(GameCopy.game_id.in_(game_ids), GameCopy.game_status == "available", GameCopy.deleted_at.is_(None)).group_by(GameCopy.game_id)

        copies_rows = (await db.execute(copies_stmt)).all()
        copies_map = {game_id: int(count) for game_id, count in copies_rows}

        for game in games:
            item = GameSearchItem.model_validate(game)
            item.available_copies = copies_map.get(game.id, 0)
            items.append(item)

    return GameSearchResponse(total=total, page=page, page_size=page_size, total_pages=total_pages, items=items)

@router.post("/{game_id}/predict-duration", response_model=DurationPredictionResponse)
async def predict_game_duration(game_id: uuid.UUID, payload: DurationPredictionRequest, db: AsyncSession = Depends(get_db)):
    game = await db.get(Game, game_id)
    if game is None or game.deleted_at is not None: raise HTTPException(status_code=404, detail="Nie znaleziono gry")
    try:
        prediction = predict_duration_for_game(game, players_count=payload.players_count, new_players_count=payload.new_players_count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return DurationPredictionResponse(game_id=game_id, title=game.title, players_count=payload.players_count, new_players_count=payload.new_players_count, **prediction)