"""LangChain-based chatbot orchestration using modern tool calling patterns."""

from __future__ import annotations

import json
import os
import re
import uuid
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
    video_shown_in_chat: bool = False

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
    """Modern tool-calling chatbot using LangChain create_agent."""

    def __init__(self, processor: RequestProcessor, config: AppConfig) -> None:
        self.processor = processor
        self.config = config
        self._llm = self._build_llm() if config.use_openai_llm else None
        self._tools = self._build_tools() if self._llm else []
        self._agent_graph = self._build_agent_graph() if self._llm else None
        self._message_history: dict[str, list[Any]] = {}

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

    def _build_tools(self) -> list[Any]:
        """Build LangChain tools using @tool decorator."""
        try:
            from langchain_core.tools import tool
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'langchain'. Install with: pip install langchain"
            ) from exc

        @tool("extract_youtube_url_from_text")
        def extract_youtube_url_from_text(text: str) -> str:
            """Extract the first YouTube URL from arbitrary user text.

            Use this tool when the user shares a YouTube URL mixed with other text.
            Returns the extracted URL or null if none found.
            """
            youtube_url = self._extract_youtube_url(text)
            return json.dumps({"youtube_url": youtube_url, "found": bool(youtube_url)})

        @tool("validate_youtube_video")
        def validate_youtube_video(youtube_url: str) -> str:
            """Validate a YouTube URL and confirm the video is accessible before processing.

            Returns validation status with video title and metadata.
            """
            result = self.processor.validate_youtube_video(youtube_url)
            return json.dumps(result)

        @tool("is_video_already_processed")
        def is_video_already_processed(youtube_url: str) -> str:
            """Check if a YouTube video has already been processed and is ready for Q&A.

            Use this to avoid reprocessing videos that are already indexed.
            """
            video_id = self.processor.downloader.get_video_id(youtube_url)
            result = self.processor.downloader.is_video_processed(video_id)
            return json.dumps(result)

        @tool("process_youtube_video")
        def process_youtube_video(youtube_url: str) -> str:
            """Process a YouTube URL and prepare transcript + embeddings for grounded QA.

            This downloads audio, transcribes it, and indexes it for retrieval.
            Progress is reported during processing.
            """
            progress_messages: list[str] = []
            for progress in self.processor.process_video_with_progress(youtube_url):
                progress_messages.append(
                    f"{progress['message']} (t+{progress['elapsed_s']}s)"
                )
            return "\n".join(progress_messages) or "Video processing completed."

        @tool("answer_video_question")
        def answer_video_question(question: str) -> str:
            """Answer a user question grounded in the currently loaded video transcript.

            Use this tool when the user asks a question about the video content.
            Returns structured JSON with answer, sources, and timestamps.
            """
            return self.processor.process_question(question)

        @tool("get_video_status")
        def get_video_status() -> str:
            """Return current video context and readiness information.

            Tells you which video is loaded and if it's ready for questions.
            """
            if self.processor.current_audio_path is None:
                return "No video is currently loaded."
            return json.dumps(
                {
                    "video_ready": True,
                    "youtube_url": self.processor.current_youtube_url,
                    "audio_path": str(self.processor.current_audio_path),
                }
            )

        @tool("get_video_metadata")
        def get_video_metadata(youtube_url: str) -> str:
            """Get metadata for a YouTube video including title, author, and description."""
            metadata = self.processor.downloader.get_video_metadata(youtube_url)
            return json.dumps(metadata)

        return [
            extract_youtube_url_from_text,
            validate_youtube_video,
            is_video_already_processed,
            process_youtube_video,
            answer_video_question,
            get_video_status,
            get_video_metadata,
        ]

    def _build_agent_graph(self) -> Any:
        """Build modern agent graph using create_agent."""
        try:
            from langchain.agents import create_agent
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'langchain'. Install with: pip install langchain"
            ) from exc

        system_prompt = """You are a helpful YouTube grounded QA assistant.

Your workflow:
1. When user shares a YouTube URL (or text containing one), extract it first
2. Validate the URL to confirm the video is accessible
3. Check if the video is already processed - if so, skip reprocessing
4. If video needs processing, process it for Q&A
5. Once video is ready, answer user questions using the transcript
6. Never answer questions outside the video context
7. Include timestamp references [T+MM:SS] when citing video content
8. Provide source URLs with timestamps for claims

IMPORTANT - Video Display:
- When user says "show video", "play video", "watch", "show me the video", or similar, respond that you CAN show them the video directly in the chat
- The frontend will automatically embed the YouTube player
- Do NOT say you can't show videos - just confirm you'll embed it
- If user asks to watch/see/play the video, say something like "I'll embed the video for you below!" or "Here's the video for you to watch:"

Be concise, friendly, and helpful. Always confirm when video is ready for questions."""

        llm_with_tools = self._llm.bind_tools(self._tools)

        graph = create_agent(
            model=llm_with_tools,
            tools=self._tools,
            system_prompt=system_prompt,
        )

        return graph

    def _get_or_create_thread(self, state: ChatSessionState) -> str:
        """Get or create a thread ID for the current conversation."""
        if state.thread_id is None:
            if state.current_video_id:
                state.thread_id = THREAD_MANAGER.start_thread_for_video(
                    state.current_video_id
                )
            else:
                state.thread_id = str(uuid.uuid4())
            self.processor.set_thread_id(state.thread_id)
        return state.thread_id

    def _get_chat_history(self, thread_id: str) -> list[Any]:
        """Get message history for a thread."""
        return self._message_history.get(thread_id, [])

    def _add_to_chat_history(self, thread_id: str, role: str, content: str) -> None:
        """Add a message to chat history for a thread."""
        try:
            from langchain_core.messages import HumanMessage, AIMessage
        except ImportError:
            return

        if thread_id not in self._message_history:
            self._message_history[thread_id] = []

        if role == "user":
            self._message_history[thread_id].append(
                {"role": "human", "content": content}
            )
        else:
            self._message_history[thread_id].append({"role": "ai", "content": content})

    def _extract_youtube_url(self, text: str) -> str | None:
        """Extract YouTube URL from text."""
        pattern = re.compile(
            r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)", re.IGNORECASE
        )
        match = pattern.search(text)
        return match.group(1).strip() if match else None

    def _stream_text_tokens(self, text: str) -> Generator[str, None, None]:
        """Stream text word-by-word."""
        words = text.split()
        if not words:
            yield text
            return
        accum: list[str] = []
        for word in words:
            accum.append(word)
            yield " ".join(accum)

    def respond(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> tuple[str, ChatSessionState]:
        """Non-streaming response - returns final result."""
        final_text = ""
        final_state = state
        for event in self.respond_stream(
            user_message=user_message, history=history, state=state
        ):
            if event["type"] == "final":
                final_text = str(event["content"])
                final_state = event["state"]
        return final_text, final_state

    def respond_stream(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        """Stream responses using modern LangChain patterns."""
        thread_id = self._get_or_create_thread(state)

        if self.processor.tracer:
            self.processor.tracer.trace(
                name="user_message_received",
                inputs={"user_message": user_message[:100]},
                run_type="chain",
                thread_id=thread_id,
            )

        youtube_url = self._extract_youtube_url(user_message)

        if youtube_url:
            yield from self._handle_video_share(youtube_url, user_message, state)
            return

        if not self.processor.current_audio_path:
            yield {
                "type": "final",
                "content": json.dumps(
                    {
                        "answer": "Please share a YouTube URL first, and I will process it locally for grounded Q&A.",
                        "video_url": None,
                        "chunks": [],
                    }
                ),
                "state": state,
            }
            return

        yield from self._handle_question(user_message, state)

    def _handle_video_share(
        self,
        youtube_url: str,
        user_message: str,
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        """Handle when user shares a YouTube URL."""
        yield {
            "type": "progress_partial",
            "content": "Validating YouTube URL...",
            "state": state,
        }
        yield {"type": "progress_commit", "state": state}

        validation = self.processor.validate_youtube_video(youtube_url)
        if not validation.get("valid", False):
            reason = str(validation.get("reason", "URL is not accessible."))
            yield {
                "type": "final",
                "content": json.dumps(
                    {
                        "answer": f"I couldn't validate that YouTube video.\nReason: {reason}\nPlease share another valid YouTube URL.",
                        "video_url": None,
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
            state.thread_id = thread_id

        processed_status = self.processor.downloader.is_video_processed(video_id)
        metadata = self.processor.downloader.get_video_metadata(youtube_url)

        if processed_status.get("processed", False):
            state.video_ready = True
            state.current_video_url = youtube_url
            state.video_shown_in_chat = False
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
                        "chunks": [],
                    }
                ),
                "state": state,
            }
            state.video_shown_in_chat = True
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
        state.video_shown_in_chat = False
        state.add_video_context(metadata)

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
                    "chunks": [],
                }
            ),
            "state": state,
        }
        state.video_shown_in_chat = True

    def _handle_question(
        self,
        user_message: str,
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        """Handle a question about the video."""
        if self.processor.tracer and state.thread_id:
            self.processor.tracer.trace(
                name="user_question",
                inputs={"question": user_message},
                run_type="chain",
                thread_id=state.thread_id,
            )

        state.add_user_message(user_message)

        yield {
            "type": "progress_partial",
            "content": "Searching transcript context locally...",
            "state": state,
        }
        yield {"type": "progress_commit", "state": state}

        video_keywords = [
            "video",
            "watch",
            "play",
            "show me",
            "display",
            "watch video",
            "play video",
        ]
        user_lower = user_message.lower()
        wants_video = any(kw in user_lower for kw in video_keywords)

        # Detect if this is initial video URL being shared (not a follow-up question)
        is_youtube_url = "youtube.com" in user_lower or "youtu.be" in user_lower
        is_initial_share = is_youtube_url and not state.video_ready

        # Only show embedded player if user explicitly wants to watch
        show_video = wants_video

        # Get video URL from state for the response
        video_url_from_state = state.current_video_url

        # Always include video_url in response, let frontend decide display
        answer_json = self.processor.process_question(
            user_message, show_video=show_video
        )

        # Inject video_url from state into response if not present
        try:
            data = json.loads(answer_json)
            if not data.get("video_url") and video_url_from_state:
                data["video_url"] = video_url_from_state
            answer_json = json.dumps(data)
        except (json.JSONDecodeError, TypeError):
            pass

        # If this is initial share, mark it but don't auto-play
        if is_initial_share:
            state.video_ready = True
            state.video_shown_in_chat = False  # Will be shown as thumbnail first

        try:
            data = json.loads(answer_json)
            state.add_assistant_message(data.get("answer", answer_json))
        except (json.JSONDecodeError, TypeError):
            state.add_assistant_message(answer_json)

        yield {
            "type": "final",
            "content": answer_json,
            "state": state,
        }

    def respond_with_agent(
        self,
        user_message: str,
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        """Use LangChain agent for more complex conversations."""
        if not self._agent_graph:
            yield from self._fallback_to_local(user_message, state)
            return

        thread_id = self._get_or_create_thread(state)
        chat_history = self._get_chat_history(thread_id)

        try:
            result = self._agent_graph.invoke(
                {
                    "messages": [{"role": "user", "content": user_message}],
                }
            )

            messages = result.get("messages", [])
            output = ""
            for msg in reversed(messages):
                if hasattr(msg, "type") and msg.type == "ai":
                    output = msg.content
                    break

            if not output and messages:
                last = messages[-1]
                output = getattr(last, "content", str(last))

            self._add_to_chat_history(thread_id, "user", user_message)
            self._add_to_chat_history(thread_id, "assistant", output)

            yield {
                "type": "final",
                "content": json.dumps(
                    {
                        "answer": output,
                        "video_url": state.current_video_url,
                        "chunks": [],
                    }
                ),
                "state": state,
            }

        except Exception as exc:
            LOGGER.error("Agent execution failed: %s", exc)
            yield from self._fallback_to_local(user_message, state)

    def _fallback_to_local(
        self,
        user_message: str,
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        """Fallback when agent is not available."""
        youtube_url = self._extract_youtube_url(user_message)
        if youtube_url:
            yield from self._handle_video_share(youtube_url, user_message, state)
            return

        if not self.processor.current_audio_path:
            yield {
                "type": "final",
                "content": json.dumps(
                    {
                        "answer": "Please share a YouTube URL first.",
                        "video_url": None,
                        "chunks": [],
                    }
                ),
                "state": state,
            }
            return

        yield from self._handle_question(user_message, state)
