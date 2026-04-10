"""LangChain-based chatbot orchestration using tool calls."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Generator

from app.core import AppConfig, LOGGER
from app.request_processor import RequestProcessor


@dataclass
class ChatSessionState:
    """Runtime state for a chat session."""

    video_ready: bool = False
    current_video_url: str | None = None


class LangChainToolChatbot:
    """Tool-calling chatbot wrapper powered by LangChain."""

    def __init__(self, processor: RequestProcessor, config: AppConfig) -> None:
        self.processor = processor
        self.config = config
        self._tool_map = self._build_tools()
        self._llm = self._build_llm() if self.config.use_openai_llm else None
        self._llm_with_tools = (
            self._llm.bind_tools(list(self._tool_map.values()))
            if self._llm is not None
            else None
        )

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

    def _build_tools(self) -> dict[str, Any]:
        try:
            from langchain_core.tools import tool
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency 'langchain-core'. Install with: pip install langchain") from exc

        @tool("process_youtube_video")
        def process_youtube_video(youtube_url: str) -> str:
            """Process a YouTube URL and prepare transcript + embeddings for grounded QA."""
            progress_messages: list[str] = []
            for progress in self.processor.process_video_with_progress(youtube_url):
                progress_messages.append(f"{progress['message']} (t+{progress['elapsed_s']}s)")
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

        return {
            "extract_youtube_url_from_text": extract_youtube_url_from_text,
            "validate_youtube_video": validate_youtube_video,
            "process_youtube_video": process_youtube_video,
            "answer_video_question": answer_video_question,
            "get_video_status": get_video_status,
        }

    def respond(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> tuple[str, ChatSessionState]:
        final_text = ""
        final_state = state
        for event in self.respond_stream(user_message=user_message, history=history, state=state):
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
        pattern = re.compile(r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)", re.IGNORECASE)
        match = pattern.search(text)
        return match.group(1).strip() if match else None

    def respond_stream(
        self,
        user_message: str,
        history: list[dict[str, str]],
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        if self._llm_with_tools is None:
            yield from self._respond_stream_local(user_message=user_message, state=state)
            return

        try:
            from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency 'langchain-core'. Install with: pip install langchain") from exc

        system_prompt = (
            "You are a helpful YouTube grounded QA assistant.\n"
            "Rules:\n"
            "1) Always encourage the user to provide a YouTube URL if none is loaded.\n"
            "2) First call extract_youtube_url_from_text with the user's latest message.\n"
            "3) If an URL is found, call validate_youtube_video.\n"
            "4) Only if valid=true, call process_youtube_video for that URL.\n"
            "5) If valid=false, explain why and ask for another URL.\n"
            "6) If user asks a question and video is ready, call answer_video_question.\n"
            "7) Keep responses concise and friendly.\n"
            "8) Never answer outside grounded video context or related to the video."
        )

        messages: list[Any] = [SystemMessage(content=system_prompt)]
        for item in history[-12:]:
            role = item.get("role")
            content = item.get("content", "")
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(("assistant", content))
        messages.append(HumanMessage(content=user_message))

        # Let the LLM iteratively plan tools across turns (extract -> validate -> process -> answer).
        for _ in range(4):
            ai_message = self._llm_with_tools.invoke(messages)
            if not getattr(ai_message, "tool_calls", None):
                content = getattr(ai_message, "content", "") or ""
                LOGGER.info("LangChain chatbot response generated.")
                yield {"type": "final", "content": str(content), "state": state}
                return

            messages.append(ai_message)
            for call in ai_message.tool_calls:
                tool_name = call.get("name")
                args = call.get("args", {}) or {}
                emitted_tool_completion = False

                yield {
                    "type": "progress_partial",
                    "content": f"Running tool: {tool_name}",
                    "state": state,
                }

                if tool_name not in self._tool_map:
                    tool_output = f"Tool {tool_name} is unavailable."
                elif tool_name == "process_youtube_video":
                    youtube_url = str(args.get("youtube_url", "")).strip()
                    if not youtube_url:
                        tool_output = "Missing youtube_url argument for processing."
                    else:
                        progress_lines: list[str] = []
                        for progress in self.processor.process_video_with_progress(youtube_url):
                            line = f"{progress['message']} (t+{progress['elapsed_s']}s)"
                            progress_lines.append(line)
                            for partial in self._stream_text_tokens(line):
                                yield {
                                    "type": "progress_partial",
                                    "content": partial,
                                    "state": state,
                                }
                            yield {"type": "progress_commit", "state": state}
                        state.video_ready = True
                        state.current_video_url = youtube_url
                        tool_output = "\n".join(progress_lines) or "Video processing completed."
                        yield {
                            "type": "progress_partial",
                            "content": "Tool completed: process_youtube_video",
                            "state": state,
                        }
                        yield {"type": "progress_commit", "state": state}
                        emitted_tool_completion = True
                else:
                    tool_output = str(self._tool_map[tool_name].invoke(args))
                    yield {
                        "type": "progress_partial",
                        "content": f"Tool completed: {tool_name}",
                        "state": state,
                    }
                    yield {"type": "progress_commit", "state": state}
                    emitted_tool_completion = True

                if not emitted_tool_completion:
                    yield {
                        "type": "progress_partial",
                        "content": f"Tool completed: {tool_name}",
                        "state": state,
                    }
                    yield {"type": "progress_commit", "state": state}

                messages.append(
                    ToolMessage(
                        content=tool_output,
                        tool_call_id=call["id"],
                    )
                )

        yield {
            "type": "final",
            "content": (
                "I couldn't complete the tool workflow in time. "
                "Please rephrase your message or share the YouTube URL again."
            ),
            "state": state,
        }

    def _respond_stream_local(
        self,
        user_message: str,
        state: ChatSessionState,
    ) -> Generator[dict[str, Any], None, None]:
        youtube_url = self._extract_youtube_url(user_message)
        if youtube_url:
            yield {"type": "progress_partial", "content": "Validating YouTube URL...", "state": state}
            yield {"type": "progress_commit", "state": state}
            validation = self.processor.validate_youtube_video(youtube_url)
            if not bool(validation.get("valid", False)):
                reason = str(validation.get("reason", "URL is not accessible."))
                yield {
                    "type": "final",
                    "content": (
                        "I couldn't validate that YouTube video.\n"
                        f"Reason: {reason}\n"
                        "Please share another valid YouTube URL."
                    ),
                    "state": state,
                }
                return

            for progress in self.processor.process_video_with_progress(youtube_url):
                line = f"{progress['message']} (t+{progress['elapsed_s']}s)"
                for partial in self._stream_text_tokens(line):
                    yield {"type": "progress_partial", "content": partial, "state": state}
                yield {"type": "progress_commit", "state": state}

            state.video_ready = True
            state.current_video_url = youtube_url
            title = str(validation.get("title", "")).strip()
            final_text = (
                f"Video is ready for Q&A: {title}"
                if title
                else "Video is ready for Q&A."
            )
            yield {"type": "final", "content": final_text, "state": state}
            return

        if self.processor.current_audio_path is None:
            yield {
                "type": "final",
                "content": "Please share a YouTube URL first, and I will process it locally for grounded Q&A.",
                "state": state,
            }
            return

        yield {"type": "progress_partial", "content": "Searching transcript context locally...", "state": state}
        yield {"type": "progress_commit", "state": state}
        answer = self.processor.process_question(user_message)
        yield {"type": "final", "content": answer, "state": state}
