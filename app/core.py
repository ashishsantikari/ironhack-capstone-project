"""Shared configuration, logging, preprocessing, and tracing utilities."""

from __future__ import annotations

import functools
import inspect
import logging
import os
import re
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    load_dotenv = None


if load_dotenv is not None:
    load_dotenv()

os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")


LOGGER = logging.getLogger(__name__)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def setup_logging() -> None:
    """Configures application logging once."""
    level_name = os.getenv("APP_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    LOGGER.info("Logging initialized at level=%s", level_name)


def log_call(func: Any) -> Any:
    """Decorator to log function enter/success/failure events."""
    if getattr(func, "__is_logged__", False):
        return func

    if inspect.isgeneratorfunction(func):

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            LOGGER.info("Start: %s", func.__qualname__)
            try:
                for item in func(*args, **kwargs):
                    yield item
                LOGGER.info("Done: %s", func.__qualname__)
            except Exception:
                LOGGER.exception("Error: %s", func.__qualname__)
                raise

        setattr(wrapper, "__is_logged__", True)
        return wrapper

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        LOGGER.info("Start: %s", func.__qualname__)
        try:
            result = func(*args, **kwargs)
            LOGGER.info("Done: %s", func.__qualname__)
            return result
        except Exception:
            LOGGER.exception("Error: %s", func.__qualname__)
            raise

    setattr(wrapper, "__is_logged__", True)
    return wrapper


def instrument_class_methods(cls: type[Any]) -> type[Any]:
    """Wraps all callable methods in a class with logging."""
    for name, attr in vars(cls).items():
        if name.startswith("__"):
            continue
        if callable(attr):
            setattr(cls, name, log_call(attr))
    return cls


def preprocess_text(text: str) -> str:
    """Lowercases text and keeps all tokens for retrieval quality."""
    lowered = text.lower()
    tokens = re.findall(r"[a-z0-9']+", lowered)
    return " ".join(tokens).strip()


@dataclass
class AppConfig:
    """Shared runtime settings for the application."""

    data_dir: Path = Path("./data")
    audio_dir: Path = Path("./data/audio")
    transcripts_dir: Path = Path("./data/transcripts")
    chroma_dir: Path = Path("./data/chroma")
    cleaned_audio_sample_rate: int = 16000
    cleaned_audio_bitrate: str = "64k"
    whisper_model_id: str = "openai/whisper-base"
    whisper_language: str = "english"
    asr_chunk_length_s: int = 30
    asr_batch_size: int = 8
    transcription_chunk_max_seconds: float = 180.0
    transcription_overlap_ratio: float = 0.05
    transcription_min_silence_len_ms: int = 700
    transcription_seek_step_ms: int = 10
    transcription_silence_thresh_db_offset: float = -16.0
    transcription_parallel_workers: int = 30
    transcript_chunk_max_words: int = 120
    transcript_chunk_max_seconds: float = 45.0
    transcript_chunk_overlap_ratio: float = 0.10
    embedding_model_id: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_collection_name: str = "youtube_transcript_chunks"
    use_openai_transcription: bool = True
    use_openai_embeddings: bool = True
    use_openai_llm: bool = True
    local_chat_model_id: str = "Qwen/Qwen2.5-1.5B-Instruct"
    local_chat_max_new_tokens: int = 320
    local_chat_temperature: float = 0.1
    openai_api_key_env: str = "OPENAI_API_KEY"
    openai_base_url: str | None = None
    openai_transcription_model: str = "whisper-1"
    openai_embedding_model: str = "text-embedding-3-large"
    openai_chat_model: str = "gpt-4o-mini"
    fallback_to_local_on_openai_network_error: bool = True
    mlx_whisper_tiny: str = "mlx-community/whisper-tiny-mlx"
    mlx_whisper_small: str = "mlx-community/whisper-small-mlx"
    mlx_whisper_base: str = "mlx-community/whisper-base-mlx"
    use_mlx_whisper: bool = False
    use_langsmith_tracing: bool = True
    langsmith_api_key_env: str = "LANGSMITH_API_KEY"
    langsmith_endpoint: str | None = None
    langsmith_project: str = "youtube-grounded-qa"
    show_rag_diagnostics_in_chat: bool = True
    use_nearest_match_fallback: bool = True
    enforce_video_scope_guardrail: bool = False
    guardrail_min_relevance_score: float = 0.35
    top_k: int = 3
    score_threshold: float = 0.3

    def __post_init__(self) -> None:
        # Optional runtime switches; defaults remain local-first.
        self.use_openai_transcription = _env_bool(
            "USE_OPENAI_TRANSCRIPTION", self.use_openai_transcription
        )
        self.use_openai_embeddings = _env_bool(
            "USE_OPENAI_EMBEDDINGS", self.use_openai_embeddings
        )
        self.use_openai_llm = _env_bool("USE_OPENAI_LLM", self.use_openai_llm)

        # Allow model override without code edits.
        self.local_chat_model_id = os.getenv(
            "LOCAL_CHAT_MODEL_ID", self.local_chat_model_id
        )
        self.openai_chat_model = os.getenv("OPENAI_CHAT_MODEL", self.openai_chat_model)
        self.openai_embedding_model = os.getenv(
            "OPENAI_EMBEDDING_MODEL", self.openai_embedding_model
        )
        self.openai_transcription_model = os.getenv(
            "OPENAI_TRANSCRIPTION_MODEL", self.openai_transcription_model
        )
        self.use_mlx_whisper = _env_bool("USE_MLX_WHISPER", self.use_mlx_whisper)
        self.mlx_whisper_tiny = os.getenv("MLX_WHISPER_TINY", self.mlx_whisper_tiny)
        self.mlx_whisper_small = os.getenv("MLX_WHISPER_SMALL", self.mlx_whisper_small)
        self.mlx_whisper_base = os.getenv("MLX_WHISPER_BASE", self.mlx_whisper_base)
        self.openai_base_url = os.getenv("OPENAI_BASE_URL", self.openai_base_url)


@log_call
def build_openai_client(config: AppConfig) -> Any:
    """Creates an OpenAI client from app config."""
    try:
        from openai import OpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Missing dependency 'openai'. Install it with: pip install openai"
        ) from exc

    api_key = os.getenv(config.openai_api_key_env)
    if not api_key:
        raise RuntimeError(
            f"OpenAI API key not found. Set environment variable: {config.openai_api_key_env}"
        )
    if config.openai_base_url:
        return OpenAI(api_key=api_key, base_url=config.openai_base_url)
    return OpenAI(api_key=api_key)


class TraceRun:
    """Represents a LangSmith trace run lifecycle."""

    def __init__(
        self,
        *,
        enabled: bool,
        client: Any | None,
        run_id: str | None,
        name: str,
        run_type: str,
    ) -> None:
        self.enabled = enabled
        self.client = client
        self.run_id = run_id
        self.name = name
        self.run_type = run_type
        self.outputs: dict[str, Any] | None = None
        self.extra_metadata: dict[str, Any] = {}

    def set_outputs(self, outputs: dict[str, Any]) -> None:
        self.outputs = outputs

    def add_metadata(self, metadata: dict[str, Any]) -> None:
        self.extra_metadata.update(metadata)

    def __enter__(self) -> "TraceRun":
        return self

    def __exit__(self, exc_type: Any, exc: Any, _tb: Any) -> bool:
        if not self.enabled or self.client is None or self.run_id is None:
            return False
        try:
            kwargs: dict[str, Any] = {
                "end_time": datetime.now(timezone.utc),
            }
            if self.outputs is not None:
                kwargs["outputs"] = self.outputs
            if self.extra_metadata:
                kwargs["extra"] = {"metadata": self.extra_metadata}
            if exc is not None:
                kwargs["error"] = str(exc)
            self.client.update_run(self.run_id, **kwargs)
            if hasattr(self.client, "flush"):
                self.client.flush()
            LOGGER.info("LangSmith run updated: %s (%s)", self.name, self.run_id)
        except Exception:
            LOGGER.exception("Failed to update LangSmith run: %s", self.name)
        return False


class ThreadManager:
    """Manages LangSmith threads based on video context.

    A new thread is created whenever the user starts chatting about a new video.
    All traces within a conversation about that video are grouped under the same thread.
    """

    def __init__(self) -> None:
        self._current_thread_id: str | None = None
        self._current_video_id: str | None = None

    def start_thread_for_video(self, video_id: str) -> str:
        """Start a new thread for a video if not already on that video."""
        import uuid

        if self._current_video_id != video_id:
            self._current_video_id = video_id
            self._current_thread_id = str(uuid.uuid4())
            LOGGER.info("Started new LangSmith thread for video: %s", video_id)
        return self._current_thread_id or ""

    def get_current_thread(self) -> str | None:
        """Get the current thread ID."""
        return self._current_thread_id

    def reset_for_new_video(self) -> None:
        """Reset thread when user moves to a new video."""
        self._current_thread_id = None
        self._current_video_id = None


THREAD_MANAGER = ThreadManager()


class LangSmithTracer:
    """Optional LangSmith tracing wrapper with graceful fallback."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.enabled = False
        self.client: Any | None = None
        self.project_name: str = os.getenv(
            "LANGSMITH_PROJECT", self.config.langsmith_project
        )

        if not self.config.use_langsmith_tracing:
            LOGGER.info("LangSmith tracing disabled by config.")
            return

        api_key = os.getenv(self.config.langsmith_api_key_env) or os.getenv(
            "LANGCHAIN_API_KEY"
        )
        if not api_key:
            LOGGER.info(
                "LangSmith tracing disabled because neither %s nor LANGCHAIN_API_KEY is set.",
                self.config.langsmith_api_key_env,
            )
            return

        endpoint = (
            self.config.langsmith_endpoint
            or os.getenv("LANGSMITH_ENDPOINT")
            or os.getenv("LANGCHAIN_ENDPOINT")
        )

        try:
            from langsmith import Client
        except ModuleNotFoundError:
            LOGGER.warning(
                "LangSmith SDK not installed. Install with: pip install langsmith"
            )
            return

        try:
            self.client = Client(
                api_key=api_key,
                api_url=endpoint,
                auto_batch_tracing=False,
            )
            self.enabled = True
            LOGGER.info(
                "LangSmith tracing enabled for project=%s endpoint=%s",
                self.project_name,
                endpoint or "default",
            )
        except Exception:
            LOGGER.exception("Failed to initialize LangSmith client.")
            self.enabled = False

    @contextmanager
    def span(
        self,
        *,
        name: str,
        run_type: str,
        inputs: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        tags: list[str] | None = None,
        thread_id: str | None = None,
    ) -> Any:
        run_id: str | None = None
        if self.enabled and self.client is not None:
            run_id = str(uuid.uuid4())
            try:
                run_metadata = dict(metadata) if metadata else {}
                if thread_id:
                    run_metadata["thread_id"] = thread_id
                kwargs: dict[str, Any] = {
                    "project_name": self.project_name,
                    "id": run_id,
                    "start_time": datetime.now(timezone.utc),
                }
                if run_metadata:
                    kwargs["extra"] = {"metadata": run_metadata}
                if tags:
                    kwargs["tags"] = tags
                self.client.create_run(
                    name=name,
                    inputs=inputs or {},
                    run_type=run_type,
                    **kwargs,
                )
                LOGGER.info("LangSmith run created: %s (%s)", name, run_id)
            except Exception:
                LOGGER.exception("Failed to create LangSmith run: %s", name)
                run_id = None

        trace_run = TraceRun(
            enabled=self.enabled,
            client=self.client,
            run_id=run_id,
            name=name,
            run_type=run_type,
        )
        with trace_run:
            yield trace_run

    def trace(
        self,
        name: str,
        *,
        inputs: dict[str, Any] | None = None,
        outputs: dict[str, Any] | None = None,
        run_type: str = "tool",
        thread_id: str | None = None,
    ) -> None:
        if not self.enabled or self.client is None:
            return
        run_id = str(uuid.uuid4())
        try:
            run_metadata = {}
            if thread_id:
                run_metadata["thread_id"] = thread_id
            kwargs: dict[str, Any] = {
                "name": name,
                "inputs": inputs or {},
                "outputs": outputs or {},
                "run_type": run_type,
                "project_name": self.project_name,
                "id": run_id,
                "start_time": datetime.now(timezone.utc),
                "end_time": datetime.now(timezone.utc),
            }
            if run_metadata:
                kwargs["extra"] = {"metadata": run_metadata}
            self.client.create_run(**kwargs)
            LOGGER.info("LangSmith trace: %s (%s)", name, run_id)
        except Exception as e:
            LOGGER.warning("Failed to trace %s: %s", name, e)


@dataclass
class RAGDiagnostics:
    """RAG quality and execution diagnostics for each question."""

    question: str
    retrieval_attempted: bool
    retrieval_detected: bool
    augmentation_detected: bool
    llm_called: bool
    retrieved_count: int
    grounded_count: int
    nearest_fallback_used: bool
    guardrail_blocked: bool
    top_score: float
    threshold: float
    top_k: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "retrieval_attempted": self.retrieval_attempted,
            "retrieval_detected": self.retrieval_detected,
            "augmentation_detected": self.augmentation_detected,
            "llm_called": self.llm_called,
            "retrieved_count": self.retrieved_count,
            "grounded_count": self.grounded_count,
            "nearest_fallback_used": self.nearest_fallback_used,
            "guardrail_blocked": self.guardrail_blocked,
            "top_score": self.top_score,
            "threshold": self.threshold,
            "top_k": self.top_k,
        }
