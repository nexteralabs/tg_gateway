"""Pydantic schemas for channels"""

from typing import Literal

from pydantic import BaseModel, Field, SecretStr


class ChannelRegisterIn(BaseModel):
    """Channel registration request"""

    channel_id: str = Field(..., description="Unique channel identifier")
    telegram_chat_id: str = Field(..., description="Telegram chat ID")
    bot_token: SecretStr = Field(..., description="Telegram bot token for this channel")
    callback_url: str | None = Field(
        None, description="Callback URL for message forwarding (required for MESSAGE channels)"
    )
    channel_type: Literal["MESSAGE", "PROMPT"] = Field(
        "MESSAGE", description="Channel type: MESSAGE or PROMPT"
    )


class ChannelSendIn(BaseModel):
    """Send message request (matches MVP reference exactly)"""

    channel_id: str = Field(..., description="Channel to send to")
    text: str = Field(..., description="Message text")
    topic_id: int | None = Field(None, description="Forum topic to send into")


class TopicIn(BaseModel):
    """Open a forum topic: one per discussion"""

    title: str = Field(..., min_length=1, max_length=128, description="Topic title")


class ChannelOut(BaseModel):
    """Channel info response"""

    channel_id: str
    telegram_chat_id: str
