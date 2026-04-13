"""Gradio UI layer."""

from __future__ import annotations

import json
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
        self.chatbot_engine = LangChainToolChatbot(
            processor=processor, config=self.config
        )
        self.welcome_message = "Hi! I'm your YouTube Q&A assistant. You can chat naturally with me. When you share a YouTube URL, I will process it and keep you updated with timing at each stage."

    def launch(self) -> Any:
        try:
            import gradio as gr
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'gradio'. Install it with: pip install gradio"
            ) from exc

        css = """
        @import url('https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap');
        
        * {
            font-family: 'Roboto', sans-serif;
        }
        
        .chat-shell {
            max-width: 800px;
            margin: 0 auto;
            font-size: 16px;
        }
        .chat-card {
            background: #fff;
            border-radius: 16px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.1);
            padding: 20px;
            margin: 10px;
        }
        .header-title {
            font-size: 1.8rem;
            font-weight: 700;
            color: #1a1a2e;
        }
        .header-subtitle {
            font-size: 1rem;
            color: #666;
        }
        .chat-container {
            min-height: 400px;
            padding: 15px;
        }
        .user-bubble, .assistant-bubble {
            max-width: 80%;
            padding: 12px 16px;
            border-radius: 12px;
            font-size: 1rem;
        }
        .user-bubble {
            background: #3b82f6;
            color: white;
            border-bottom-right-radius: 4px;
        }
        .assistant-bubble {
            background: #f3f4f6;
            color: #1a1a2e;
            border-bottom-left-radius: 4px;
        }
        .message-input {
            font-size: 1rem;
            padding: 12px;
            width: 100%;
        }
        .message-input input {
            border: none !important;
        }
        .message-input .add-button, 
        .message-input [data-testid="file-upload"],
        .message-input [class*="file"] {
            display: none !important;
        }
        .send-btn, .clear-btn {
            font-size: 1rem;
            padding: 10px 20px;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        @media (max-width: 900px) {
            .chat-shell { max-width: 95vw; }
            .chat-card { padding: 15px; }
            .header-title { font-size: 1.5rem; }
            .chat-container { min-height: 300px; }
        }
        """

        ASSISTANT_AVATAR = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI2NCIgaGVpZ2h0PSI2NCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSIjNjZhNWU3Ij48cGF0aCBkPSJNMTIgMkM2LjQ4IDIgMiA2LjQ4IDIgMTJzNC40OCAxMCAxMCAxMCAxMC00LjQ4IDEwLTEwUzE3LjUyIDIgMTIgMnptMCAxOGMtNC40MSAwLTgtMy41OS04LThzMy41OS04IDgtOCA4IDMuNTkgOCA4LTMuNTkgOC04IDh6bS0xLTRjMC0uNTUuNDUtMSAxLTFzMSAuNDUgMSAxLS41NSAxLTEtMS0xLTEtMXoiLz48L3N2Zz4="

        USER_AVATAR = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI2NCIgaGVpZ2h0PSI2NCIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSIjNDJiNTdkIj48Y2lyY2xlIGN4PSIxMiIgY3k9IjEyIiByPSIxMCIvPjwvc3ZnPg=="

        with gr.Blocks(title="YouTube Grounded QA") as app:
            app.theme = gr.themes.Soft()
            with gr.Column(elem_classes=["chat-shell"]):
                with gr.Column(elem_classes=["chat-card"]):
                    with gr.Column(elem_classes=["header-container"]):
                        gr.Markdown(
                            '<span class="header-title">🎬 YouTube Grounded Q&A</span>'
                        )
                        gr.Markdown(
                            '<span class="header-subtitle">Chat with any YouTube video using AI-powered analysis</span>'
                        )

                    with gr.Column(elem_classes=["chat-container"]):
                        chatbot = gr.Chatbot(
                            label="",
                            value=[
                                {"role": "assistant", "content": self.welcome_message}
                            ],
                            show_label=False,
                            avatar_images=(USER_AVATAR, ASSISTANT_AVATAR),
                            allow_file_downloads=False,
                        )
                    state = gr.State(
                        ChatSessionState(
                            video_ready=False,
                            current_video_url=None,
                            current_video_id=None,
                        )
                    )
                    msg = gr.Textbox(
                        label="",
                        placeholder="Say hi, ask a question, or paste a YouTube URL anytime...",
                        scale=4,
                        elem_classes=["message-input"],
                        show_label=False,
                        container=False,
                    )
                    send_btn = gr.Button("Send", elem_classes=["send-btn"], scale=1)
                    clear_btn = gr.Button("Clear", elem_classes=["clear-btn"], scale=1)

                    msg.submit(
                        fn=self._handle_chat_turn,
                        inputs=[msg, chatbot, state],
                        outputs=[msg, chatbot, state],
                    )
                    send_btn.click(
                        fn=self._handle_chat_turn,
                        inputs=[msg, chatbot, state],
                        outputs=[msg, chatbot, state],
                    )
                    clear_btn.click(
                        fn=self._reset_chat,
                        inputs=None,
                        outputs=[chatbot, state],
                    )

        app.launch(css=css)

    def _reset_chat(self) -> tuple[list[dict[str, str]], ChatSessionState]:
        from app.core import THREAD_MANAGER

        THREAD_MANAGER.reset_for_new_video()
        return (
            [{"role": "assistant", "content": self.welcome_message}],
            ChatSessionState(
                video_ready=False, current_video_url=None, current_video_id=None
            ),
        )

    def _extract_first_youtube_url(self, text: str) -> str | None:
        pattern = re.compile(
            r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)", re.IGNORECASE
        )
        match = pattern.search(text)
        return match.group(1).strip() if match else None

    def _create_youtube_embed(self, url: str) -> str | None:
        video_id = None
        if "youtu.be/" in url:
            match = re.search(r"youtu\.be/([a-zA-Z0-9_-]{11})", url)
            if match:
                video_id = match.group(1)
        elif "youtube.com/watch" in url:
            match = re.search(r"[?&]v=([a-zA-Z0-9_-]{11})", url)
            if match:
                video_id = match.group(1)
        elif "youtube.com/embed/" in url:
            match = re.search(r"youtube\.com/embed/([a-zA-Z0-9_-]{11})", url)
            if match:
                video_id = match.group(1)

        if video_id:
            return f"""
            <iframe 
                width="100%" 
                height="280" 
                src="https://www.youtube.com/embed/{video_id}?rel=0" 
                frameborder="0" 
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" 
                allowfullscreen
                style="border-radius: 12px;"
            ></iframe>
            """
        return None

    def _handle_chat_turn(
        self,
        user_message: str,
        history: list[dict[str, Any]],
        state: ChatSessionState,
    ) -> Generator[tuple[str, list[dict[str, Any]], ChatSessionState], None, None]:
        import gradio as gr

        text = user_message.strip()
        if not text:
            yield "", history, state
            return

        # Use dictionary format consistently for all messages
        history.append({"role": "user", "content": text})

        tool_message_index: int | None = None
        try:
            for event in self.chatbot_engine.respond_stream(
                user_message=text,
                history=[],
                state=state,
            ):
                event_type = str(event.get("type", ""))
                if event_type == "progress_partial":
                    content = str(event.get("content", ""))
                    if content.startswith("Running tool:"):
                        tool_name = content.replace("Running tool:", "").strip()
                        tool_message = {
                            "role": "assistant",
                            "content": f"⏳ Processing with {tool_name}...",
                            "metadata": {
                                "title": f"⚙️ {tool_name}",
                                "status": "pending",
                            },
                        }
                        history.append(tool_message)
                        tool_message_index = len(history) - 1
                        yield "", history, state
                    elif tool_message_index is not None:
                        history[tool_message_index] = {
                            "role": "assistant",
                            "content": content,
                            "metadata": {"title": f"⚙️ Processing", "status": "done"},
                        }
                        yield "", history, state
                    continue

                if event_type == "progress_commit":
                    if tool_message_index is not None:
                        history.pop()
                        tool_message_index = None
                    continue

                if event_type == "final":
                    content = str(event.get("content", ""))
                    state = event.get("state", state)

                    try:
                        data = json.loads(content)
                        answer_text = data.get("answer", content)
                        video_url = data.get("video_url")
                        show_video = data.get("show_video", False)
                        chunks = data.get("chunks", [])
                        diagnostics = data.get("diagnostics")
                    except (json.JSONDecodeError, TypeError):
                        answer_text = content
                        video_url = None
                        show_video = False
                        chunks = []
                        diagnostics = None

                    if tool_message_index is not None:
                        history.pop()
                        tool_message_index = None

                    # Show inline video player if show_video flag is True
                    if show_video and video_url:
                        embed_html = self._create_youtube_embed(video_url)
                        if embed_html:
                            history.append(
                                {
                                    "role": "assistant",
                                    "content": embed_html,
                                }
                            )

                    # Always show the answer text
                    history.append(
                        {
                            "role": "assistant",
                            "content": answer_text,
                        }
                    )

                    # Show source chunks
                    for chunk in chunks:
                        timestamped_url = chunk.get("timestamped_url", "")
                        start_secs = chunk.get("start_seconds", 0)
                        chunk_text = chunk.get("text", "")[:200]

                        if timestamped_url:
                            chunk_display = f"📍 [{start_secs}s] {chunk_text}...\n🔗 {timestamped_url}"
                        else:
                            chunk_display = f"📍 [{start_secs}s] {chunk_text}..."
                        history.append(
                            {
                                "role": "assistant",
                                "content": chunk_display,
                            }
                        )

                    # Show diagnostics if available
                    if diagnostics:
                        diag_text = f"**RAG Diagnostics:**\n- Retrieved: {diagnostics.get('retrieved_count', 0)}\n- Grounded: {diagnostics.get('grounded_count', 0)}\n- Score: {diagnostics.get('top_score', 0):.2%}"
                        history.append(
                            {
                                "role": "assistant",
                                "content": diag_text,
                            }
                        )

                    yield "", history, state
                    continue

            return
        except Exception as exc:
            answer = (
                f"I ran into an issue while processing your request. Details: {exc}"
            )

        history.append({"role": "assistant", "content": answer})
        yield "", history, state
