import asyncio

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMediaGroup

from app.services.post_generation.user_facing_errors import (
    format_telegram_error,
    generation_exception_message,
)
from app.services.telegram_album import album_item_to_drop, send_album


def _bad_request(message: str) -> TelegramBadRequest:
    return TelegramBadRequest(
        method=SendMediaGroup(chat_id=1, media=[]),
        message=message,
    )


def test_message_number_is_one_based():
    error = _bad_request(
        'Bad Request: failed to send message #4 with the error message "WEBPAGE_CURL_FAILED"'
    )
    assert album_item_to_drop(error, 5) == 3
    assert album_item_to_drop(error, 3) is None


def test_single_unfetchable_photo_drops_the_only_item():
    error = _bad_request('Bad Request: failed to get HTTP URL content')
    assert album_item_to_drop(error, 1) == 0
    assert album_item_to_drop(error, 3) is None


def test_unrelated_error_is_not_a_drop():
    error = _bad_request("Bad Request: chat not found")
    assert album_item_to_drop(error, 4) is None


class _FakeBot:
    def __init__(self, fail_urls: set[str]):
        self.fail_urls = fail_urls
        self.groups: list[list[str]] = []
        self.photos: list[str] = []
        self.texts: list[str] = []

    async def send_media_group(self, *, chat_id, media, **kwargs):
        urls = [item.media for item in media]
        self.groups.append(urls)
        for index, url in enumerate(urls, start=1):
            if url in self.fail_urls:
                raise _bad_request(
                    f'Bad Request: failed to send message #{index} with the error message "WEBPAGE_CURL_FAILED"'
                )

    async def send_photo(self, *, chat_id, photo, caption, parse_mode=None, **kwargs):
        self.photos.append(photo)
        if photo in self.fail_urls:
            raise _bad_request('Bad Request: WEBPAGE_CURL_FAILED')

    async def send_message(self, *, chat_id, text, parse_mode=None, **kwargs):
        self.texts.append(text)


def test_send_album_drops_the_fourth_image_and_retries():
    bot = _FakeBot({"https://cdn.example/bad.jpg"})
    images = [
        "https://cdn.example/1.jpg",
        "https://cdn.example/2.jpg",
        "https://cdn.example/3.jpg",
        "https://cdn.example/bad.jpg",
        "https://cdn.example/5.jpg",
    ]
    sent = asyncio.run(
        send_album(bot, chat_id=1, images=images, caption="<b>Audi</b>")
    )

    assert sent == [
        "https://cdn.example/1.jpg",
        "https://cdn.example/2.jpg",
        "https://cdn.example/3.jpg",
        "https://cdn.example/5.jpg",
    ]
    assert bot.groups[-1] == sent
    assert bot.texts == []


def test_send_album_falls_back_to_text_when_every_image_fails():
    bot = _FakeBot({"https://cdn.example/only.jpg"})
    sent = asyncio.run(
        send_album(
            bot,
            chat_id=1,
            images=["https://cdn.example/only.jpg"],
            caption="caption",
        )
    )
    assert sent == []
    assert bot.photos == ["https://cdn.example/only.jpg"]
    assert bot.texts == ["caption"]


def test_send_album_reraises_unrelated_bad_request():
    class _ChatBot(_FakeBot):
        async def send_media_group(self, *, chat_id, media, **kwargs):
            raise _bad_request("Bad Request: chat not found")

    with pytest.raises(TelegramBadRequest, match="chat not found"):
        asyncio.run(
            send_album(
                _ChatBot(set()),
                chat_id=1,
                images=["https://cdn.example/1.jpg", "https://cdn.example/2.jpg"],
                caption="caption",
            )
        )


def test_missing_post_error_is_not_shown_as_a_generation_failure():
    text = format_telegram_error("Post 5296 is no longer available", request_id=None)
    assert text == "❌ This post is no longer available. Generate it again, then publish."
    assert "We could not finish generating" not in text
    assert "5296" not in generation_exception_message("Post 5296 is no longer available")
