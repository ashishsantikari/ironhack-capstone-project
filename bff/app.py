"""BFF (Backend-for-Frontend) FastAPI layer - wraps existing chatbot for Astro frontend."""

from __future__ import annotations

import json
from typing import Any, AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core import AppConfig
from app.langchain_chatbot import ChatSessionState, LangChainToolChatbot
from app.request_processor import RequestProcessor
from app.audio_downloader import AudioDownloader
from app.audio_processor import AudioProcessor
from app.text_embeddings import TextEmbeddings
from app.vector_db import VectorDB
from app.llm_integration import LlmIntegration


app = FastAPI(title="YouTube Q&A Chatbot BFF")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    message: str
    history: list[dict[str, str]] = []


class ChatResponse(BaseModel):
    answer: str
    video_url: str | None = None
    chunks: list[dict[str, Any]] = []
    show_video: bool = False


class BFF:
    def __init__(self):
        self._config: AppConfig | None = None
        self._processor: RequestProcessor | None = None
        self._chatbot: LangChainToolChatbot | None = None
        self._state: ChatSessionState | None = None
        self._available = False
        self._error = ""

    def initialize(self) -> bool:
        try:
            self._config = AppConfig()
            downloader = AudioDownloader(config=self._config)
            audio_processor = AudioProcessor(config=self._config)
            embeddings = TextEmbeddings(config=self._config)
            vector_db = VectorDB(config=self._config)
            llm = LlmIntegration(config=self._config)
            self._processor = RequestProcessor(
                config=self._config,
                downloader=downloader,
                audio_processor=audio_processor,
                embeddings=embeddings,
                vector_db=vector_db,
                llm=llm,
            )
            self._chatbot = LangChainToolChatbot(
                processor=self._processor, config=self._config
            )
            self._state = ChatSessionState()
            self._available = True
            return True
        except Exception as e:
            self._error = str(e)
            return False

    @property
    def available(self) -> bool:
        return self._available

    @property
    def error(self) -> str:
        return self._error

    def get_status(self) -> dict[str, Any]:
        if not self._available:
            raise HTTPException(status_code=503, detail="Backend not available")
        if self._state is None:
            raise HTTPException(status_code=503, detail="Backend not initialized")
        return {
            "video_ready": self._state.video_ready,
            "current_video_url": self._state.current_video_url,
            "video_title": self._state.video_title,
        }

    def chat(
        self, message: str, history: list[dict[str, str]]
    ) -> tuple[str, ChatSessionState | None, str | None, list, bool]:
        if not self._available:
            raise HTTPException(status_code=503, detail="Backend not available")
        if self._chatbot is None or self._state is None:
            raise HTTPException(status_code=503, detail="Backend not initialized")

        text = message.strip()
        if not text:
            raise HTTPException(status_code=400, detail="Empty message")

        full_response = None
        video_url = None
        chunks = []
        show_video = False

        for event in self._chatbot.respond_stream(
            user_message=text,
            history=history,
            state=self._state,
        ):
            event_type = str(event.get("type", ""))
            if event_type == "final":
                content = str(event.get("content", ""))
                self._state = event.get("state", self._state)

                try:
                    data = json.loads(content)
                    full_response = data.get("answer", content)
                    video_url = data.get("video_url") or (
                        chunks[0].get("youtube_url") or chunks[0].get("timestamped_url")
                        if chunks
                        else None
                    )
                    chunks = data.get("chunks", [])
                    show_video = data.get("show_video", False) or bool(video_url)
                except (json.JSONDecodeError, TypeError):
                    full_response = content
                    show_video = bool(
                        self._state.current_video_url if self._state else None
                    )

        if full_response is None:
            raise HTTPException(status_code=500, detail="No response generated")

        return full_response, self._state, video_url, chunks, show_video

    def reset(self) -> None:
        if self._state is not None:
            self._state = ChatSessionState()
        if self._processor is not None:
            self._processor.current_youtube_url = None
            self._processor.current_audio_path = None
            self._processor.current_video_metadata = {}


bff = BFF()
bff.initialize()


@app.get("/health")
async def health_check() -> dict[str, str]:
    if bff.available:
        return {"status": "healthy", "backend": "available"}
    return {"status": "degraded", "backend": "unavailable", "error": bff.error}


@app.get("/status")
async def get_status() -> dict[str, Any]:
    return bff.get_status()


@app.post("/chat", response_model=ChatResponse)
async def chat(message: ChatMessage) -> ChatResponse:
    answer, state, video_url, chunks, show_video = bff.chat(
        message.message, message.history
    )
    state_video_url = state.current_video_url if state else video_url
    return ChatResponse(
        answer=answer, video_url=state_video_url, chunks=chunks, show_video=show_video
    )


@app.post("/stream")
async def stream_chat(message: ChatMessage):
    """Streaming endpoint using SSE."""
    from fastapi.responses import StreamingResponse

    async def event_generator():
        # Use standardized error format: {"type": "error", "content": "message"}
        if not bff.available:
            yield 'data: {"type": "error", "content": "Backend not available"}\n\n'
            yield 'data: {"type": "done"}\n\n'
            return

        if bff._chatbot is None or bff._state is None:
            yield 'data: {"type": "error", "content": "Backend not initialized"}\n\n'
            yield 'data: {"type": "done"}\n\n'
            return

        text = message.message.strip()
        if not text:
            yield 'data: {"type": "error", "content": "Empty message"}\n\n'
            yield 'data: {"type": "done"}\n\n'
            return

        try:
            for event in bff._chatbot.respond_stream(
                user_message=text,
                history=message.history,
                state=bff._state,
            ):
                event_type = str(event.get("type", ""))
                content = event.get("content")

                if event_type == "final":
                    bff._state = event.get("state", bff._state)

                yield f"data: {json.dumps({'type': event_type, 'content': content})}\n\n"

            # Always send done event on successful completion
            yield 'data: {"type": "done"}\n\n'

        except Exception as e:
            # Handle exceptions gracefully - send error event and close stream
            error_msg = f"Stream error: {str(e)}"
            yield f"data: {json.dumps({'type': 'error', 'content': error_msg})}\n\n"
            yield 'data: {"type": "done"}\n\n'

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/reset")
async def reset_session() -> dict[str, str]:
    bff.reset()
    return {"status": "reset"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
