import asyncio
from typing import Any

from app.config import settings
from app.core.bot import bot
from app.core.logger import logger
from app.services.telegram_album import send_album

_forum_publish_lock = asyncio.Lock()


def _pace_seconds_after_media_group(media_count: int) -> float:
    """Delay between topic posts in the same forum (~20 msgs/min group limit)."""
    return max(1.0, media_count * settings.FORUM_PUBLISH_SECONDS_PER_IMAGE)


class ForumPublishService:
    async def publish(self, payload: dict[str, Any]) -> None:
        texts_by_language = payload.get("texts_by_language") or []
        images = payload.get("images") or []

        if not texts_by_language or not images:
            logger.error(
                "publish_post payload missing texts_by_language or images",
                extra={"keys": list(payload.keys())},
            )
            return

        topic_by_lang = settings.forum_topic_ids_by_lang
        chat_id = settings.TELEGRAM_FORUM_CHAT_ID

        async with _forum_publish_lock:
            for entry in texts_by_language:
                lang = (entry.get("lang") or "").lower()
                text = entry.get("text") or ""
                message_thread_id = topic_by_lang.get(lang)

                if message_thread_id is None:
                    logger.warning(
                        "Unknown language in publish_post payload, skipping",
                        extra={"lang": lang, "known_langs": list(topic_by_lang.keys())},
                    )
                    continue

                sent = await send_album(
                    bot,
                    chat_id=chat_id,
                    images=images[:5],
                    caption=text,
                    message_thread_id=message_thread_id,
                )
                logger.info(
                    "Forum publish succeeded",
                    extra={
                        "lang": lang,
                        "message_thread_id": message_thread_id,
                        "image_count": len(sent),
                    },
                )
                await asyncio.sleep(_pace_seconds_after_media_group(max(len(sent), 1)))
