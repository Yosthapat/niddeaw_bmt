from uuid import UUID

from fastapi import APIRouter

from app.deps import SupabaseDep
from app.models.achievement import Achievement
from app.services import achievement_service

router = APIRouter(prefix="/api/achievements", tags=["public-achievements"])


@router.get("", response_model=list[Achievement])
def list_achievements(supabase: SupabaseDep, player_id: UUID | None = None) -> list[Achievement]:
    """The Hall of Fame's trophy cabinet: who won what, outside the club.
    With `player_id`, one member's trophies, for their profile."""
    return achievement_service.list_all(supabase, str(player_id) if player_id else None)
