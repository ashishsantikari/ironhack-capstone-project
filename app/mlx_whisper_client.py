"""MLX Whisper client using OpenAI-compatible API."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.core import AppConfig, LOGGER, build_openai_client


class MLXWhisperClient:
    """OpenAI-compatible Whisper client for MLX models running on local server."""

    SUPPORTED_MODELS = {
        "tiny": "mlx-community/whisper-tiny-mlx",
        "small": "mlx-community/whisper-small-mlx",
        "base": "mlx-community/whisper-base-mlx",
    }

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._client: Any | None = None
        self._base_url = config.openai_base_url or "http://localhost:8000/v1"

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = build_openai_client(self.config)
        return self._client

    def transcribe(
        self,
        audio_path: Path,
        model: str | None = None,
        language: str = "en",
    ) -> dict[str, Any]:
        """Transcribe audio file using MLX Whisper via OpenAI-compatible API.

        Args:
            audio_path: Path to the audio file
            model: Model ID (defaults to config.whisper_model_id)
            language: Language code (default: en)

        Returns:
            Dict with 'words' list containing word, start, end for each segment
        """
        if model is None:
            model = self.config.whisper_model_id

        model = self._resolve_model_alias(model)

        client = self._get_client()

        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        try:
            with audio_path.open("rb") as audio_file:
                response = client.audio.transcriptions.create(
                    model=model,
                    file=audio_file,
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                    language=language,
                )
        except Exception as exc:
            raise RuntimeError(
                f"MLX Whisper transcription failed for model {model}: {exc}"
            ) from exc

        words = self._parse_response(response)
        return {"words": words, "model": model, "language": language}

    def _resolve_model_alias(self, model: str) -> str:
        """Resolve short model names to full MLX model IDs."""
        normalized = model.lower().strip()

        if normalized in self.SUPPORTED_MODELS:
            return self.SUPPORTED_MODELS[normalized]

        if normalized == "openai/whisper-tiny":
            return self.SUPPORTED_MODELS["tiny"]
        if normalized == "openai/whisper-small":
            return self.SUPPORTED_MODELS["small"]
        if normalized == "openai/whisper-base":
            return self.SUPPORTED_MODELS["base"]

        return model

    def _parse_response(self, response: Any) -> list[dict[str, Any]]:
        """Parse OpenAI-style transcription response into word segments."""
        words: list[dict[str, Any]] = []

        segments = getattr(response, "segments", None)
        if segments is None and isinstance(response, dict):
            segments = response.get("segments", [])
        if segments is None:
            segments = []

        for segment in segments:
            word = (
                getattr(segment, "text", None)
                if not isinstance(segment, dict)
                else segment.get("text")
            )
            start = (
                getattr(segment, "start", None)
                if not isinstance(segment, dict)
                else segment.get("start")
            )
            end = (
                getattr(segment, "end", None)
                if not isinstance(segment, dict)
                else segment.get("end")
            )

            if word is None or start is None or end is None:
                continue

            clean_word = str(word).strip()
            if not clean_word:
                continue

            words.append(
                {
                    "word": clean_word,
                    "start": float(start),
                    "end": float(end),
                }
            )

        return words

    def get_available_models(self) -> list[str]:
        """List available Whisper models from the OpenAI-compatible server."""
        try:
            client = self._get_client()
            models = client.models.list()
            whisper_models = [m.id for m in models.data if "whisper" in m.id.lower()]
            return sorted(whisper_models)
        except Exception as exc:
            LOGGER.warning(f"Could not fetch model list: {exc}")
            return list(self.SUPPORTED_MODELS.values())

    def get_all_available_models(self) -> list[dict[str, str]]:
        """Get all available models from the server with metadata.

        Returns:
            List of dicts with 'id', 'created', 'owned_by' for each model
        """
        try:
            client = self._get_client()
            models_response = client.models.list()
            return [
                {
                    "id": m.id,
                    "created": getattr(m, "created", 0),
                    "owned_by": getattr(m, "owned_by", "unknown"),
                }
                for m in models_response.data
            ]
        except Exception as exc:
            LOGGER.warning(f"Could not fetch all models: {exc}")
            whisper_models = self.get_available_models()
            return [{"id": m, "created": 0, "owned_by": "mlx"} for m in whisper_models]

    def health_check(self) -> dict[str, Any]:
        """Check if the MLX Whisper server is accessible and has models loaded."""
        try:
            models = self.get_available_models()

            server_health = self._check_server_engine_status()

            if server_health.get("loaded_count", 0) == 0:
                return {
                    "status": "no_models_loaded",
                    "base_url": self._base_url,
                    "available_models": models,
                    "server_info": server_health,
                    "message": "Server is running but no models are loaded. Load whisper models on the server.",
                }

            return {
                "status": "ok",
                "base_url": self._base_url,
                "available_models": models,
                "server_info": server_health,
            }
        except Exception as exc:
            return {
                "status": "error",
                "base_url": self._base_url,
                "error": str(exc),
            }

    def _check_server_engine_status(self) -> dict[str, Any]:
        """Check the MLX engine status from the server health endpoint."""
        try:
            import urllib.request

            with urllib.request.urlopen(
                f"{self._base_url.rstrip('/v1')}/health", timeout=5
            ) as resp:
                return json.loads(resp.read().decode())
        except Exception:
            return {}
