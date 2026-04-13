"""LangChain-based chatbot orchestration using tool calls."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Generator

from app.core import AppConfig, LOGGER, THREAD_MANAGER
from app.request_processor import RequestProcessor


@dataclass
class ChatSessionState:
    """Runtime state for a chat session."""

    video_ready: bool = False
    current_video_url: str | None = None
    current_video_id: str | None = None
    video_title: str | None = None
    video_description: str | None = None
    video_author: str | None = None
    video_publish_date: str | None = None
    chat_history: list[dict[str, str]] = field(default_factory=list)
    thread_id: str | None = None
    video_shown_in_chat: bool = False  # NEW: track if video player has been shown

    def __post_init__(self) -> None:
        if self.chat_history is None:
            self.chat_history = []

    def start_new_thread_for_video(self, video_id: str) -> str:
        """Start a new thread when user chats about a new video."""
        self.thread_id = THREAD_MANAGER.start_thread_for_video(video_id)
        self.current_video_id = video_id
        return self.thread_id

    def get_thread_id(self) -> str | None:
        """Get the current thread ID."""
        return self.thread_id

    def add_video_context(self, metadata: dict[str, Any]) -> None:
        self.video_title = str(metadata.get("title", "")).strip()
        self.video_description = str(metadata.get("description", "")).strip()
        self.video_author = str(metadata.get("author", "")).strip()
        self.video_publish_date = str(metadata.get("publish_date", "")).strip()

    def get_video_context_for_prompt(self) -> str:
        parts = []
        if self.video_title:
            parts.append(f"Video Title: {self.video_title}")
        if self.video_author:
            parts.append(f"Channel/Author: {self.video_author}")
        if self.video_publish_date:
            parts.append(f"Published: {self.video_publish_date}")
        if self.video_description:
            desc = self.video_description[:500]
            if len(self.video_description) > 500:
                desc += "..."
            parts.append(f"Description: {desc}")
        if parts:
            return (
                "\n".join(parts)
                + "\n\nThe video has been processed and indexed. You can now answer questions about its content."
            )
        return ""

    def add_user_message(self, message: str) -> None:
        self.chat_history.append({"role": "user", "content": message})

    def add_assistant_message(self, message: str) -> None:
        self.chat_history.append({"role": "assistant", "content": message})

    def get_chat_history_text(self) -> str:
        if not self.chat_history:
            return ""
        lines = []
        for msg in self.chat_history[-10:]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            lines.append(
                f"User: {content}" if role == "user" else f"Assistant: {content}"
            )
        return "\n".join(lines)


class LangChainToolChatbot:
    """Tool-calling chatbot using LangChain AgentExecutor."""

    def __init__(self, processor: RequestProcessor, config: AppConfig) -> None:
        self.processor = processor
        self.config = config
        self._llm = self._build_llm() if self.config.use_openai_llm else None
        self._agent_executor = self._build_agent_executor() if self._llm else None

    def _build_llm(self) -> Any:
        try:
            from langchain_openai import ChatOpenAI
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependencies 'langchain' and/or 'langchain-openai'. "
                "Install with: pip install langchain langchain-openai"
            ) from exc

        api_key = os.getenv(self.config.openai_api_key_env, "")
        if not api_key:
            raise RuntimeError(
                f"Missing OpenAI API key for LangChain chatbot. "
                f"Set {self.config.openai_api_key_env} in your environment."
            )

        return ChatOpenAI(
            model=self.config.openai_chat_model,
            temperature=0,
            api_key=api_key,
            base_url=self.config.openai_base_url,
            timeout=30,
            max_retries=1,
        )

    def _build_agent_executor(self) -> Any:
        try:
            from langchain.agents import create_agent
            from langchain_core.tools import tool
            from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'langchain'. Install with: pip install langchain"
            ) from exc

        @tool("process_youtube_video")
        def process_youtube_video(youtube_url: str) -> str:
            """Process a YouTube URL and prepare transcript + embeddings for grounded QA."""
            progress_messages: list[str] = []
            for progress in self.processor.process_video_with_progress(youtube_url):
                progress_messages.append(
                    f"{progress['message']} (t+{progress['elapsed_s']}s)"
                )
            return "\n".join(progress_messages) or "Video processing completed."

        @tool("validate_youtube_video")
        def validate_youtube_video(youtube_url: str) -> str:
            """Validate a YouTube URL and confirm the video is accessible before processing."""
            result = self.processor.validate_youtube_video(youtube_url)
            return json.dumps(result)

        @tool("extract_youtube_url_from_text")
        def extract_youtube_url_from_text(text: str) -> str:
            """Extract the first YouTube URL from arbitrary user text."""
            youtube_url = self._extract_youtube_url(text)
            return json.dumps({"youtube_url": youtube_url, "found": bool(youtube_url)})

        @tool("answer_video_question")
        def answer_video_question(question: str) -> str:
            """Answer a user question grounded in the currently loaded video and it's context."""
            return self.processor.process_question(question)

        @tool("get_video_status")
        def get_video_status() -> str:
            """Return current video context and readiness information."""
            if self.processor.current_audio_path is None:
                return "No video is currently loaded."
            return json.dumps(
                {
                    "video_ready": True,
                    "youtube_url": self.processor.current_youtube_url,
                    "audio_path": str(self.processor.current_audio_path),
                }
            )

        tools = [
            extract_youtube_url_from_text,
            validate_youtube_video,
            process_youtube_video,
            answer_video_question,
            get_video_status,
        ]

        system_prompt = """You are a helpful YouTube grounded QA assistant.
Your workflow:
1) If user shares a YouTube URL, validate it and process the video for Q&A.
2) If video is already processed, answer questions about it using the transcript.
3) If no video is loaded, encourage the user to share a YouTube URL.
4) Never answer questions outside the video context.
5) Keep responses concise and friendly.
6) Include timestamp references [T+MM:SS] when citing video content.
7) Provide source URLs with timestamps for claims."""

        agent = create_agent(
            self._llm,
            tools,
            system_prompt=system_prompt,
        )
        return agent

    def respond(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> tuple[str, ChatSessionState]:
        final_text = ""
        final_state = state
        for event in self.respond_stream(
            user_message=user_message, history=history, state=state
        ):
            if event["type"] == "final":
                final_text = str(event["content"])
                final_state = event["state"]
        return final_text, final_state

    def _stream_text_tokens(self, text: str) -> Generator[str, None, None]:
        """Streams text token-by-token (word-wise incremental content)."""
        words = text.split()
        if not words:
            yield text
            return
        accum: list[str] = []
        for word in words:
            accum.append(word)
            yield " ".join(accum)

    def _extract_youtube_url(self, text: str) -> str | None:
        pattern = re.compile(
            r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)", re.IGNORECASE
        )
        match = pattern.search(text)
        return match.group(1).strip() if match else None

    def respond_stream(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        # Always use local flow for now - the agent integration needs more setup
        yield from self._respond_stream_local(user_message=user_message, state=state)
        return

    def _respond_stream_local(
        self,
        user_message: str,
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        if state.thread_id is None:
            import uuid
            from app.core import THREAD_MANAGER

            if state.current_video_id:
                state.thread_id = THREAD_MANAGER.start_thread_for_video(
                    state.current_video_id
                )
            else:
                state.thread_id = str(uuid.uuid4())
            self.processor.set_thread_id(state.thread_id)

            if self.processor.tracer:
                self.processor.tracer.trace(
                    name="conversation_start",
                    inputs={"user_message": user_message[:100]},
                    run_type="chain",
                    thread_id=state.thread_id,
                )

        youtube_url = self._extract_youtube_url(user_message)
        if youtube_url:
            yield {
                "type": "progress_partial",
                "content": "Validating YouTube URL...",
                "state": state,
            }
            yield {"type": "progress_commit", "state": state}
            validation = self.processor.validate_youtube_video(youtube_url)
            if not bool(validation.get("valid", False)):
                reason = str(validation.get("reason", "URL is not accessible."))
                yield {
                    "type": "final",
                    "content": json.dumps(
                        {
                            "answer": (
                                "I couldn't validate that YouTube video.\n"
                                f"Reason: {reason}\n"
                                "Please share another valid YouTube URL."
                            ),
                            "video_url": None,
                            "show_video": False,
                            "chunks": [],
                        }
                    ),
                    "state": state,
                }
                return

            video_id = self.processor.downloader.get_video_id(youtube_url)
            if state.current_video_id != video_id:
                thread_id = state.start_new_thread_for_video(video_id)
                self.processor.set_thread_id(thread_id)

            processed_status = self.processor.downloader.is_video_processed(video_id)
            metadata = self.processor.downloader.get_video_metadata(youtube_url)

            if processed_status.get("processed", False):
                state.video_ready = True
                state.current_video_url = youtube_url
                state.video_shown_in_chat = False  # Reset flag for new/cached video
                state.add_video_context(metadata)
                self.processor.current_video_metadata = metadata
                self.processor.current_audio_path = (
                    self.processor.downloader.find_downloaded_audio(video_id)
                )
                final_text = (
                    f"Video already processed! Found cached data for: {metadata.get('title', 'video')}\n\n"
                    f"{state.get_video_context_for_prompt()}\n\n"
                    "Feel free to ask any questions about the video!"
                )
                yield {
                    "type": "final",
                    "content": json.dumps(
                        {
                            "answer": final_text,
                            "video_url": youtube_url,
                            "show_video": True,  # Show video after processing
                            "chunks": [],
                        }
                    ),
                    "state": state,
                }
                state.video_shown_in_chat = True  # Mark as shown
                return

            for progress in self.processor.process_video_with_progress(youtube_url):
                line = f"{progress['message']} (t+{progress['elapsed_s']}s)"
                for partial in self._stream_text_tokens(line):
                    yield {
                        "type": "progress_partial",
                        "content": partial,
                        "state": state,
                    }
                yield {"type": "progress_commit", "state": state}

            state.video_ready = True
            state.current_video_url = youtube_url
            state.video_shown_in_chat = False  # Reset flag for new video
            state.add_video_context(metadata)
            chat_history_text = state.get_chat_history_text()
            final_text = (
                f"Video is ready for Q&A: {metadata.get('title', 'video')}\n\n"
                f"{state.get_video_context_for_prompt()}"
            )
            yield {
                "type": "final",
                "content": json.dumps(
                    {
                        "answer": final_text,
                        "video_url": youtube_url,
                        "show_video": True,  # Show video after processing
                        "chunks": [],
                    }
                ),
                "state": state,
            }
            state.video_shown_in_chat = True  # Mark as shown
            return

        if state.current_video_id and state.thread_id:
            if self.processor.tracer is not None:
                self.processor.tracer.trace(
                    name="user_question",
                    inputs={"question": user_message},
                    run_type="chat",
                    thread_id=state.thread_id,
                )

        if self.processor.current_audio_path is None:
            yield {
                "type": "final",
                "content": json.dumps(
                    {
                        "answer": "Please share a YouTube URL first, and I will process it locally for grounded Q&A.",
                        "video_url": None,
                        "show_video": False,
                        "chunks": [],
                    }
                ),
                "state": state,
            }
            return

        state.add_user_message(user_message)

        video_context = state.get_video_context_for_prompt()

        yield {
            "type": "progress_partial",
            "content": "Searching transcript context locally...",
            "state": state,
        }
        yield {"type": "progress_commit", "state": state}

        # Show video player only on first question after video is ready
        show_video = state.video_ready and not state.video_shown_in_chat
        answer_json = self.processor.process_question(
            user_message, show_video=show_video
        )

        # Mark video as shown after first answer
        if show_video:
            state.video_shown_in_chat = True

        state.add_assistant_message(answer_json)
        yield {
            "type": "final",
            "content": answer_json,
            "state": state,
        }
