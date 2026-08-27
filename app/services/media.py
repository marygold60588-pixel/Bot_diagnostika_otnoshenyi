"""Living-contact media slots. Files are optional placeholders until real assets are added."""

from __future__ import annotations

import logging
from pathlib import Path

from aiogram.types import FSInputFile, Message

logger = logging.getLogger(__name__)

MEDIA_DIR = Path(__file__).resolve().parents[1] / "media"

# kind: photo | video | animation
CONTACT_POINTS: dict[str, dict[str, str | None]] = {
    "intro": {
        "kind": "video",
        "file": "videos/01_intro.mp4",
        "caption": None,
        "sound": None,
    },
    "after_result": {
        "kind": "video",
        "file": "videos/02_role.mp4",
        "caption": None,
        "sound": None,
    },
    "before_meeting": {
        "kind": "video",
        "file": "videos/03_before_meeting.mp4",
        "caption": None,
        "sound": None,
    },
    "stage_transition": {
        "kind": "animation",
        "file": "stage_transition.mp4",
        "caption": None,
        "sound": None,
    },
}


class MediaService:
    PROTECT_CONTENT = True

    @staticmethod
    def _protect(kwargs: dict) -> dict:
        kwargs.setdefault("protect_content", MediaService.PROTECT_CONTENT)
        return kwargs

    @staticmethod
    async def send_text(message: Message, text: str, **kwargs):
        return await message.answer(text, **MediaService._protect(kwargs))

    @staticmethod
    def resolve_path(point_id: str) -> Path | None:
        spec = CONTACT_POINTS.get(point_id)
        if not spec or not spec.get("file"):
            logger.info("[MEDIA_DEBUG] resolve_path %s: no spec/file", point_id)
            return None
        path = MEDIA_DIR / str(spec["file"])
        exists = path.is_file()
        logger.info(
            "[MEDIA_DEBUG] resolve_path %s looked=%s is_file=%s",
            point_id,
            path,
            exists,
        )
        if not exists:
            return None
        return path

    @staticmethod
    async def send_contact(message: Message, point_id: str) -> bool:
        spec = CONTACT_POINTS.get(point_id)
        path = MediaService.resolve_path(point_id)
        if spec is None or path is None:
            logger.info(
                "[MEDIA_DEBUG] send_contact %s result=False spec=%s path=%s",
                point_id,
                None if spec is None else spec.get("file"),
                path,
            )
            return False
        kind = spec.get("kind") or "photo"
        caption = spec.get("caption") or None
        media = FSInputFile(path)
        protect = {"protect_content": MediaService.PROTECT_CONTENT}
        try:
            if kind == "video":
                await message.answer_video(media, caption=caption, **protect)
            elif kind == "animation":
                await message.answer_animation(media, caption=caption, **protect)
            elif kind == "document":
                await message.answer_document(media, caption=caption, **protect)
            elif kind == "audio":
                await message.answer_audio(media, caption=caption, **protect)
            elif kind == "voice":
                await message.answer_voice(media, caption=caption, **protect)
            else:
                await message.answer_photo(media, caption=caption, **protect)
        except Exception:
            logger.exception(
                "[MEDIA_DEBUG] send_contact %s result=EXC kind=%s path=%s",
                point_id,
                kind,
                path,
            )
            raise
        logger.info(
            "[MEDIA_DEBUG] send_contact %s result=True kind=%s path=%s",
            point_id,
            kind,
            path,
        )
        return True
