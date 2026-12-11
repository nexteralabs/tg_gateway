"""Telegram handlers for prompt domain"""

from aiogram import Router
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command

from ...core.db import get_conn
from ...core.notifier import schedule_callback
from . import models

router = Router()


@router.message(Command("ping"))
async def ping_handler(m: Message):
    """Health check command"""
    await m.reply("pong")


@router.callback_query()
async def button_response_handler(cq: CallbackQuery):
    """Handle button clicks on prompts"""
    if not cq.data:
        return await cq.answer("invalid")
    try:
        pid, oid = cq.data.split(":", 1)
    except Exception:
        return await cq.answer("invalid")

    label: str | None = None
    async for aconn in get_conn():
        label = await models.resolve_option_label(aconn, pid, oid)
        if not label:
            return await cq.answer("expired")

        # Get prompt details for confirmation message
        prompt_data = await models.get_prompt(aconn, pid)
        prompt_text = prompt_data["text"] if prompt_data else f"prompt {pid}"

        callback_info = await models.mark_answered(
            aconn,
            pid,
            answer_type="option",
            value=label,
            user_id=cq.from_user.id,
            username=cq.from_user.username,
        )

    if callback_info is not None:
        schedule_callback(callback_info["callback_url"], callback_info["payload"])

    assert label is not None  # guarded by early return above
    # Send popup notification
    await cq.answer(f"Selected: {label}")

    # Send visible confirmation message with distinct styling
    if label.lower() in ["approve", "approved", "accept", "accepted", "yes"]:
        style = "**Approved**"  # No emoji for Windows
    elif label.lower() in ["reject", "rejected", "decline", "declined", "no", "deny", "denied"]:
        style = "**Rejected**"  # No emoji for Windows
    else:
        style = f"**{label.title()}**"

    # Truncate prompt text if too long
    display_text = prompt_text[:50] + "..." if len(prompt_text) > 50 else prompt_text

    # Use the bot that received the callback query (correct bot for multi-bot setups)
    if cq.bot and cq.message:
        await cq.bot.send_message(
            chat_id=cq.message.chat.id, text=f"{style}: {display_text}", parse_mode="Markdown"
        )

        # Remove buttons
        try:
            await cq.bot.edit_message_reply_markup(
                chat_id=cq.message.chat.id,
                message_id=cq.message.message_id,
                reply_markup=None,
            )
        except Exception:
            pass
