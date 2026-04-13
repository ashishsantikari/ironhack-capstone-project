"""Gradio UI layer - Simple ChatInterface."""

from __future__ import annotations

import json
import re
from typing import Any

from app.core import AppConfig
from app.langchain_chatbot import ChatSessionState, LangChainToolChatbot
from app.request_processor import RequestProcessor


class UserInterface:
    """Chat interface wrapper."""

    def __init__(self, processor: RequestProcessor) -> None:
        self.processor = processor
        self.config = AppConfig()
        self.chatbot_engine = LangChainToolChatbot(
            processor=processor, config=self.config
        )
        self.state = ChatSessionState(
            video_ready=False,
            current_video_url=None,
            current_video_id=None,
        )
        self.welcome_message = "Hi! I'm your YouTube Q&A assistant. Share a YouTube URL and I'll answer questions about the video content."

    def chat_fn(self, message: str, history: list[dict[str, str]]) -> str:
        text = message.strip()
        if not text:
            return ""

        try:
            full_response = ""
            for event in self.chatbot_engine.respond_stream(
                user_message=text,
                history=history,
                state=self.state,
            ):
                event_type = str(event.get("type", ""))
                if event_type == "final":
                    content = str(event.get("content", ""))
                    self.state = event.get("state", self.state)

                    try:
                        data = json.loads(content)
                        answer_text = data.get("answer", content)
                    except (json.JSONDecodeError, TypeError):
                        answer_text = content

                    full_response = answer_text

            return full_response

        except Exception as exc:
            return f"I ran into an issue: {exc}"

    def launch(self) -> Any:
        try:
            import gradio as gr
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'gradio'. Install it with: pip install gradio"
            ) from exc

        css = """
        .gradio-container {
            max-width: 70% !important;
            margin: 0 auto !important;
        }
        
        @media (max-width: 900px) {
            .gradio-container {
                max-width: 100% !important;
            }
        }
        """

        demo = gr.ChatInterface(
            fn=self.chat_fn,
            title="YouTube Grounded Q&A",
            description=self.welcome_message,
        )

        demo.launch(css=css)
