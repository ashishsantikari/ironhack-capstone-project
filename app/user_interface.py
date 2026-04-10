"""Gradio UI layer."""

from __future__ import annotations

import re
from typing import Any, Generator

from app.core import AppConfig
from app.langchain_chatbot import ChatSessionState, LangChainToolChatbot
from app.request_processor import RequestProcessor


class UserInterface:
    """Chat interface wrapper."""

    def __init__(self, processor: RequestProcessor) -> None:
        self.processor = processor
        self.config = AppConfig()
        self.chatbot_engine = LangChainToolChatbot(processor=processor, config=self.config)
        self.welcome_message = (
            "Hi! I’m your YouTube Q&A assistant. You can chat naturally with me. "
            "When you share a YouTube URL, I will process it and keep you updated with timing at each stage."
        )

    def launch(self) -> None:
        try:
            import gradio as gr
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency 'gradio'. Install it with: pip install gradio") from exc

        css = """
        .chat-shell {
            max-width: 70vw;
            margin: 0 auto;
        }
        @media (max-width: 900px) {
            .chat-shell {
                max-width: 95vw;
            }
        }
        """

        with gr.Blocks(title="YouTube Grounded QA", css=css) as app:
            with gr.Column(elem_classes=["chat-shell"]):
                gr.Markdown("## YouTube Grounded Q&A")
                chatbot = gr.Chatbot(
                    label="Assistant",
                    value=[{"role": "assistant", "content": self.welcome_message}],
                )
                state = gr.State(ChatSessionState(video_ready=False, current_video_url=None))
                msg = gr.Textbox(
                    label="Message",
                    placeholder="Say hi, ask a question, or paste a YouTube URL anytime",
                )
                clear_btn = gr.Button("Clear")

                msg.submit(
                    fn=self._handle_chat_turn,
                    inputs=[msg, chatbot, state],
                    outputs=[msg, chatbot, state],
                )
                clear_btn.click(
                    fn=self._reset_chat,
                    inputs=None,
                    outputs=[chatbot, state],
                )

        app.launch()

    def _reset_chat(self) -> tuple[list[dict[str, str]], ChatSessionState]:
        return (
            [{"role": "assistant", "content": self.welcome_message}],
            ChatSessionState(video_ready=False, current_video_url=None),
        )

    def _extract_first_youtube_url(self, text: str) -> str | None:
        pattern = re.compile(r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)", re.IGNORECASE)
        match = pattern.search(text)
        return match.group(1).strip() if match else None

    def _handle_chat_turn(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> Generator[tuple[str, list[dict[str, str]], ChatSessionState], None, None]:
        text = user_message.strip()
        if not text:
            yield "", history, state
            return

        history.append({"role": "user", "content": text})
        streaming_index: int | None = None
        last_partial: str = ""
        try:
            for event in self.chatbot_engine.respond_stream(
                user_message=text,
                history=history[:-1],
                state=state,
            ):
                event_type = str(event.get("type", ""))
                if event_type == "progress_partial":
                    partial = str(event.get("content", ""))
                    last_partial = partial
                    rendered_partial = self._render_status_message(partial, loading=True)
                    if streaming_index is None:
                        history.append({"role": "assistant", "content": rendered_partial})
                        streaming_index = len(history) - 1
                    else:
                        history[streaming_index]["content"] = rendered_partial
                    yield "", history, state
                    continue

                if event_type == "progress_commit":
                    if streaming_index is not None:
                        history[streaming_index]["content"] = self._render_status_message(
                            last_partial or "Completed.",
                            loading=False,
                        )
                    streaming_index = None
                    last_partial = ""
                    yield "", history, state
                    continue

                if event_type == "final":
                    answer = str(event.get("content", ""))
                    state = event.get("state", state)
                    history.append({"role": "assistant", "content": answer})
                    yield "", history, state
                    continue

            return
        except Exception as exc:
            answer = (
                "I ran into an issue while processing your request. "
                f"Details: {exc}"
            )

        history.append({"role": "assistant", "content": answer})
        yield "", history, state

    def _render_status_message(self, status: str, loading: bool) -> str:
        title = "Working on it" if loading else "Done"
        icon = "⏳" if loading else "✅"
        message = status.strip() or ("Processing..." if loading else "Completed.")
        return f"{icon} **{title}**\n\n{message}"
