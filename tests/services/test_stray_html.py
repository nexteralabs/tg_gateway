"""Text that is not Telegram HTML is escaped on its way to Telegram: prompts, photo captions, /send."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from tg_gateway.core import telegram_bot
from tg_gateway.services.channels import service as channel_service
from tg_gateway.services.prompts import service as prompt_service

TEXT = "<b>Refund</b> for <order-id>?"
ESCAPED = "<b>Refund</b> for &lt;order-id>?"
CHANNEL = {"telegram_chat_id": "-100123", "bot_token": "token"}


async def _fake_conn():
    yield object()


@pytest.mark.parametrize(
    ("media_url", "method", "field"),
    [
        (None, "send_message", "text"),
        ("https://example.com/receipt.png", "send_photo", "caption"),
    ],
)
async def test_prompt_is_escaped_for_telegram_and_stored_as_written(media_url, method, field):
    sent = AsyncMock(return_value=SimpleNamespace(message_id=11))
    bot = SimpleNamespace(**{method: sent})
    create = AsyncMock(return_value=("#5", {"chat_id": "-100123"}))
    with (
        patch.object(prompt_service, "get_conn", _fake_conn),
        patch.object(telegram_bot, "get_conn", _fake_conn),
        patch.object(telegram_bot, "get_bot_by_token", AsyncMock(return_value=bot)),
        patch("tg_gateway.services.channels.models.get_channel", AsyncMock(return_value=CHANNEL)),
        patch.object(prompt_service.models, "create_prompt", create),
        patch.object(prompt_service.models, "set_message_id", AsyncMock()),
        patch.object(prompt_service.models, "set_message_map", AsyncMock()),
    ):
        await prompt_service.create_and_post_prompt(
            chat_id=None,
            channel_id="support-bot",
            text=TEXT,
            media_path=None,
            media_url=media_url,
            options=[],
            callback_url=None,
            correlation_id=None,
            ttl_sec=60,
        )
    assert sent.await_args.kwargs[field] == ESCAPED
    assert create.await_args.kwargs["text"] == TEXT


async def test_channel_message_is_escaped():
    bot = SimpleNamespace(send_message=AsyncMock())
    with (
        patch.object(channel_service, "get_conn", _fake_conn),
        patch.object(channel_service.models, "get_channel", AsyncMock(return_value=CHANNEL)),
        patch.object(channel_service, "get_bot_by_token", AsyncMock(return_value=bot)),
    ):
        await channel_service.send_to_channel("support-bot", TEXT)
    assert bot.send_message.await_args.kwargs["text"] == ESCAPED
