"""Send a Telegram photo album, skipping URLs Telegram cannot download."""

import re
from typing import Any

from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InputMediaPhoto

from app.core.logger import logger

_FAILED_MESSAGE = re.compile(r"failed to send message #(\d+)", re.IGNORECASE)
_MAX_ALBUM = 10


def album_item_to_drop(error: BaseException, item_count: int) -> int | None:
    """Return the 0-based album index Telegram rejected.

    `failed to send message #4` is the 4th item. A single photo that Telegram
    cannot fetch has no message index, so the only item is dropped.
    """
    if item_count <= 0 or _is_parse_error(error):
        return None
    text = str(error)
    match = _FAILED_MESSAGE.search(text)
    if match:
        index = int(match.group(1)) - 1
        if 0 <= index < item_count:
            return index
        return None
    if item_count == 1 and _is_unfetchable_media(text):
        return 0
    return None


def _is_parse_error(error: BaseException) -> bool:
    return "can't parse entities" in str(error).lower()


def _is_unfetchable_media(text: str) -> bool:
    lowered = text.lower()
    return (
        "webpage_curl_failed" in lowered
        or "webpage_media_empty" in lowered
        or "failed to get http url content" in lowered
    )


def _thread_kwargs(message_thread_id: int | None) -> dict[str, Any]:
    if message_thread_id is None:
        return {}
    return {"message_thread_id": message_thread_id}


def _build_media_group(
    images: list[str],
    caption: str,
    parse_mode: ParseMode | None,
) -> list[InputMediaPhoto]:
    media: list[InputMediaPhoto] = []
    for index, url in enumerate(images):
        if index == 0:
            media.append(InputMediaPhoto(media=url, caption=caption, parse_mode=parse_mode))
        else:
            media.append(InputMediaPhoto(media=url))
    return media


async def send_album(
    bot,
    *,
    chat_id: int | str,
    images: list[str],
    caption: str,
    message_thread_id: int | None = None,
    parse_mode: ParseMode | None = ParseMode.HTML,
) -> list[str]:
    """Send photos as an album. Drop any URL Telegram cannot fetch and retry.

    One photo is sent with send_photo. No remaining photos falls back to the
    caption as a text message. Returns the URLs that were actually sent.
    """
    urls = [url.strip() for url in images if url and str(url).strip()][:_MAX_ALBUM]
    mode = parse_mode
    parse_retried = False
    thread = _thread_kwargs(message_thread_id)

    while True:
        try:
            if not urls:
                await bot.send_message(
                    chat_id=chat_id,
                    text=caption,
                    parse_mode=mode,
                    **thread,
                )
                return []
            if len(urls) == 1:
                await bot.send_photo(
                    chat_id=chat_id,
                    photo=urls[0],
                    caption=caption,
                    parse_mode=mode,
                    **thread,
                )
                return list(urls)
            await bot.send_media_group(
                chat_id=chat_id,
                media=_build_media_group(urls, caption, mode),
                **thread,
            )
            return list(urls)
        except TelegramBadRequest as exc:
            if _is_parse_error(exc) and mode is not None and not parse_retried:
                mode = None
                parse_retried = True
                continue
            drop_at = album_item_to_drop(exc, len(urls))
            if drop_at is None:
                raise
            dropped = urls.pop(drop_at)
            logger.warning(
                "Dropped image Telegram could not fetch",
                extra={"url": dropped, "index": drop_at, "error": str(exc)},
            )
