import contextlib
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, UploadFile, status

from app.db_utils import rows
from app.deps import AdminDep, SupabaseDep
from app.models.achievement import MAX_PEOPLE, Achievement, AchievementCreate, AchievementUpdate
from app.services import achievement_service
from app.services.achievement_service import PHOTO_BUCKET, PHOTO_MAX_PX
from app.services.image_service import avatar_path, resize_jpeg, storage_path_from_url

router = APIRouter(prefix="/api/admin/achievements", tags=["admin-achievements"])

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5MB — same as receipts and sponsor logos
# Content-addressed (achievement id + hash of the bytes), so a year is safe.
PHOTO_CACHE_SECONDS = "31536000"


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Achievement not found")


def _check_players(supabase: SupabaseDep, player_ids: list[str]) -> None:
    if achievement_service.missing_players(supabase, player_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ไม่พบสมาชิกบางคนที่เลือก")


def _one(supabase: SupabaseDep, achievement_id: UUID) -> dict[str, Any]:
    result = supabase.table("achievements").select("*").eq("id", str(achievement_id)).limit(1).execute()
    found = rows(result)
    if not found:
        raise _not_found()
    return found[0]


def _view(supabase: SupabaseDep, row: dict[str, Any]) -> Achievement:
    return achievement_service.with_players(supabase, [row])[0]


def _forget(supabase: SupabaseDep, photo_url: str | None) -> None:
    """Remove a photo nothing points at any more. Best effort: a failure
    costs some storage, never the edit. A photo shipped with the frontend
    is not in the bucket and is left alone."""
    if not photo_url:
        return
    stale = storage_path_from_url(photo_url, PHOTO_BUCKET)
    if stale:
        with contextlib.suppress(Exception):
            supabase.storage.from_(PHOTO_BUCKET).remove([stale])


@router.get("", response_model=list[Achievement])
def list_achievements(supabase: SupabaseDep, admin: AdminDep) -> list[Achievement]:
    return achievement_service.list_all(supabase)


@router.post("", response_model=Achievement, status_code=status.HTTP_201_CREATED)
def create_achievement(payload: AchievementCreate, supabase: SupabaseDep, admin: AdminDep) -> Achievement:
    player_ids = [str(pid) for pid in payload.player_ids]
    _check_players(supabase, player_ids)
    result = (
        supabase.table("achievements")
        .insert(
            {
                "event_name": payload.event_name,
                "event_date": payload.event_date.isoformat(),
                "level": payload.level,
                "place": payload.place,
                "player_ids": player_ids,
                "guest_names": payload.guest_names,
            }
        )
        .execute()
    )
    return _view(supabase, rows(result)[0])


@router.patch("/{achievement_id}", response_model=Achievement)
def update_achievement(
    achievement_id: UUID, payload: AchievementUpdate, supabase: SupabaseDep, admin: AdminDep
) -> Achievement:
    updates = payload.model_dump(mode="json", exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update")
    if "player_ids" in updates or "guest_names" in updates:
        current = _one(supabase, achievement_id)
        player_ids = updates.get("player_ids", current.get("player_ids") or [])
        guest_names = updates.get("guest_names", current.get("guest_names") or [])
        if not 1 <= len(player_ids) + len(guest_names) <= MAX_PEOPLE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=f"ใส่คนที่ไปแข่ง 1–{MAX_PEOPLE} คน"
            )
        if len(set(player_ids)) != len(player_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="เลือกสมาชิกซ้ำ")
        if "player_ids" in updates:
            _check_players(supabase, updates["player_ids"])
    result = supabase.table("achievements").update(updates).eq("id", str(achievement_id)).execute()
    updated = rows(result)
    if not updated:
        raise _not_found()
    return _view(supabase, updated[0])


@router.post("/{achievement_id}/photo", response_model=Achievement)
async def upload_photo(
    achievement_id: UUID, file: UploadFile, supabase: SupabaseDep, admin: AdminDep
) -> Achievement:
    contents = await file.read(MAX_PHOTO_BYTES + 1)  # never more than one byte past the limit
    if len(contents) > MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Photo too large (max 5MB)"
        )
    try:
        photo = resize_jpeg(contents, PHOTO_MAX_PX)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported image type") from None

    previous_url = _one(supabase, achievement_id).get("photo_url")
    # Named like avatars, by content: a new photo is a new URL, so the
    # year-long cache never shows the old one.
    path = avatar_path(str(achievement_id), photo)
    bucket = supabase.storage.from_(PHOTO_BUCKET)
    bucket.upload(path, photo, {"content-type": "image/jpeg", "cache-control": PHOTO_CACHE_SECONDS, "upsert": "true"})
    url: str = bucket.get_public_url(path)

    result = supabase.table("achievements").update({"photo_url": url}).eq("id", str(achievement_id)).execute()
    updated = rows(result)
    if not updated:
        raise _not_found()
    if previous_url != url:
        _forget(supabase, previous_url)
    return _view(supabase, updated[0])


@router.delete("/{achievement_id}/photo", response_model=Achievement)
def remove_photo(achievement_id: UUID, supabase: SupabaseDep, admin: AdminDep) -> Achievement:
    previous_url = _one(supabase, achievement_id).get("photo_url")
    result = supabase.table("achievements").update({"photo_url": None}).eq("id", str(achievement_id)).execute()
    updated = rows(result)
    if not updated:
        raise _not_found()
    _forget(supabase, previous_url)
    return _view(supabase, updated[0])


@router.delete("/{achievement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_achievement(achievement_id: UUID, supabase: SupabaseDep, admin: AdminDep) -> None:
    result = supabase.table("achievements").delete().eq("id", str(achievement_id)).execute()
    deleted = rows(result)
    if not deleted:
        raise _not_found()
    _forget(supabase, deleted[0].get("photo_url"))
