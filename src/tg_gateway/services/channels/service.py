"""Business logic for channels"""

import asyncio
import logging

import httpx

from ...core.db import get_conn
from ...core.telegram_bot import get_bot_by_token
from ...core.config import settings
from ...core.util import escape_stray_html, resolve_callback_url, validate_callback_url
from . import models

logger = logging.getLogger(__name__)


async def _channel(channel_id: str) -> dict:
    async for conn in get_conn():
        channel = await models.get_channel(conn, channel_id)
    if not channel:
        raise ValueError(f"Channel {channel_id} not registered")
    return channel


async def send_to_channel(channel_id: str, text: str, topic_id: int | None = None) -> None:
    """Send message to channel, in a forum topic when topic_id is given (bot is looked up internally)"""
    channel = await _channel(channel_id)
    bot = await get_bot_by_token(channel["bot_token"])
    await bot.send_message(
        chat_id=channel["telegram_chat_id"],
        text=escape_stray_html(text),
        message_thread_id=topic_id,
    )


async def create_topic(channel_id: str, title: str) -> int:
    """Open a forum topic in the channel's chat (a supergroup with topics): one per discussion."""
    channel = await _channel(channel_id)
    bot = await get_bot_by_token(channel["bot_token"])
    topic = await bot.create_forum_topic(chat_id=channel["telegram_chat_id"], name=title)
    return topic.message_thread_id


async def forward_to_callback(channel: dict, message_event: dict) -> bool:
    """
    Forward message to callback with retry logic (matches MVP reference).
    Returns True if successful, False if all retries failed.
    """
    callback_url = resolve_callback_url(channel["callback_url"])
    chat_id = channel["telegram_chat_id"]

    try:
        validate_callback_url(callback_url)
    except ValueError as exc:
        logger.warning("Invalid callback URL for channel %s: %s", chat_id, exc)
        return False

    async with httpx.AsyncClient(timeout=5) as client:
        for attempt in range(1, settings.CHANNEL_CALLBACK_MAX_RETRIES + 1):
            try:
                res = await client.post(callback_url, json=message_event)
                res.raise_for_status()
                return True
            except Exception as exc:
                logger.warning(
                    "Callback failed for %s (attempt %d/%d): %s",
                    chat_id,
                    attempt,
                    settings.CHANNEL_CALLBACK_MAX_RETRIES,
                    exc,
                )
                if attempt < settings.CHANNEL_CALLBACK_MAX_RETRIES:
                    await asyncio.sleep(settings.CHANNEL_CALLBACK_RETRY_DELAY)

    # All retries failed - notify channel
    await notify_offline(channel)
    return False


async def notify_offline(channel: dict) -> None:
    """Send offline notification to channel (matches MVP reference)"""
    bot = await get_bot_by_token(channel["bot_token"])
    # Send emoji to Telegram (OK), but don't log emoji (Windows constraint)
    notification_text = f"\u26a0\ufe0f {settings.CHANNEL_OFFLINE_NOTIFICATION}"
    await bot.send_message(chat_id=channel["telegram_chat_id"], text=notification_text)
