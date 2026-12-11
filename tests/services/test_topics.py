"""Forum topics: one Telegram topic per discussion.

A caller can open a topic, send and prompt into it; what the user writes in a
topic (a button or a plain reply) is forwarded with the topic id. There is no
"ID:#123 answer" reply format.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tg_gateway.services.channels import poller, service

CHANNEL = {
    "channel_id": "support-bot",
    "telegram_chat_id": "-100123",
    "bot_token": "token",
    "callback_url": "http://my-app:8000/telegram",
    "channel_type": "MESSAGE",
    "is_active": True,
}


async def _fake_conn():
    yield object()


def _message(text, thread_id=None, message_id=7):
    return SimpleNamespace(
        text=text,
        message_id=message_id,
        message_thread_id=thread_id,
        is_topic_message=thread_id is not None,
        from_user=SimpleNamespace(id=42, username="alice", first_name="U"),
        reply=AsyncMock(),
    )


async def test_create_topic_returns_its_id():
    bot = SimpleNamespace(
        create_forum_topic=AsyncMock(return_value=SimpleNamespace(message_thread_id=77))
    )
    with (
        patch.object(service, "get_conn", _fake_conn),
        patch.object(service.models, "get_channel", AsyncMock(return_value=CHANNEL)),
        patch.object(service, "get_bot_by_token", AsyncMock(return_value=bot)),
    ):
        topic_id = await service.create_topic("support-bot", "Order 1234: refund question")
    assert topic_id == 77
    bot.create_forum_topic.assert_awaited_once_with(chat_id="-100123", name="Order 1234: refund question")


async def test_send_into_a_topic():
    bot = SimpleNamespace(send_message=AsyncMock())
    with (
        patch.object(service, "get_conn", _fake_conn),
        patch.object(service.models, "get_channel", AsyncMock(return_value=CHANNEL)),
        patch.object(service, "get_bot_by_token", AsyncMock(return_value=bot)),
    ):
        await service.send_to_channel("support-bot", "hello", topic_id=77)
    bot.send_message.assert_awaited_once_with(chat_id="-100123", text="hello", message_thread_id=77)


async def test_message_channel_forwards_the_topic_and_message_id():
    forward = AsyncMock(return_value=True)
    with patch.object(poller.service, "forward_to_callback", forward):
        await poller._forward_message(CHANNEL, _message("Approve it, but after 5pm", thread_id=77))
    event = forward.await_args.args[1]
    assert event["topic_id"] == 77
    assert event["message_id"] == 7
    assert event["text"] == "Approve it, but after 5pm"
    assert event["from"] == "alice"


async def test_message_outside_a_topic_has_no_topic_id():
    forward = AsyncMock(return_value=True)
    with patch.object(poller.service, "forward_to_callback", forward):
        await poller._forward_message(CHANNEL, _message("hi"))
    assert forward.await_args.args[1]["topic_id"] is None


async def test_button_answer_callback_carries_the_topic():
    query = SimpleNamespace(
        data="#5:1",
        from_user=SimpleNamespace(id=42, username="alice"),
        message=SimpleNamespace(
            chat=SimpleNamespace(id=-100123), message_id=9, message_thread_id=77
        ),
        answer=AsyncMock(),
    )
    bot = SimpleNamespace(edit_message_reply_markup=AsyncMock())
    scheduled = []
    with (
        patch.object(poller, "get_conn", _fake_conn),
        patch(
            "tg_gateway.services.prompts.models.resolve_option_label",
            AsyncMock(return_value="Approve"),
        ),
        patch(
            "tg_gateway.services.prompts.models.mark_answered",
            AsyncMock(
                return_value={
                    "callback_url": "http://my-app/telegram",
                    "payload": {"prompt_id": "#5"},
                }
            ),
        ),
        patch.object(poller, "schedule_callback", lambda url, payload: scheduled.append(payload)),
    ):
        await poller._handle_button_callback(query, bot)
    assert scheduled == [{"prompt_id": "#5", "topic_id": 77}]


def test_there_is_no_id_reply_format():
    from tg_gateway.services.prompts import handlers

    assert not hasattr(poller, "_handle_text_response")
    assert not hasattr(handlers, "ID_REPLY_RE")


def test_prompts_no_longer_take_allow_text():
    from tg_gateway.services.prompts.schemas import PromptIn

    assert "allow_text" not in PromptIn.model_fields


async def test_a_prompt_is_posted_into_its_topic():
    from tg_gateway.services.prompts import service as prompt_service

    post = AsyncMock(return_value=11)
    with (
        patch.object(prompt_service, "get_conn", _fake_conn),
        patch(
            "tg_gateway.services.channels.models.get_channel",
            AsyncMock(return_value={"telegram_chat_id": "-100123", "bot_token": "token"}),
        ),
        patch.object(
            prompt_service.models,
            "create_prompt",
            AsyncMock(return_value=("#5", {"chat_id": "-100123"})),
        ),
        patch("tg_gateway.core.telegram_bot.post_prompt_to_chat", post),
    ):
        await prompt_service.create_and_post_prompt(
            chat_id=None,
            channel_id="support-bot",
            text="Approve the refund?",
            media_path=None,
            media_url=None,
            options=["Approve", "Reject"],
            callback_url=None,
            correlation_id="order-1234",
            ttl_sec=60,
            topic_id=77,
        )
    assert post.await_args.args[-1] == 77
