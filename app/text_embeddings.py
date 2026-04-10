"""Text embedding layer."""

from __future__ import annotations

from typing import Any

from app.core import AppConfig, LOGGER, build_openai_client


class TextEmbeddings:
    """Generates vector embeddings from text."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._model: Any | None = None
        self._openai_client: Any | None = None

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'sentence-transformers'. Install it with: pip install sentence-transformers"
            ) from exc
        self._model = SentenceTransformer(self.config.embedding_model_id)
        return self._model

    def generate_embeddings(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self.config.use_openai_embeddings:
            return self._generate_embeddings_openai(texts)
        return self._generate_embeddings_local(texts)

    def generate_content_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Generates embeddings for transcript/metadata content using the shared model."""
        return self.generate_embeddings(texts)

    def generate_question_embedding(self, question: str) -> list[float]:
        """Generates question embedding using the same shared model as content."""
        vectors = self.generate_embeddings([question])
        return vectors[0] if vectors else []

    def _generate_embeddings_openai(self, texts: list[str]) -> list[list[float]]:
        if self._openai_client is None:
            self._openai_client = build_openai_client(self.config)
        try:
            response = self._openai_client.embeddings.create(
                model=self.config.openai_embedding_model,
                input=texts,
            )
            return [item.embedding for item in response.data]
        except Exception as exc:
            if self.config.fallback_to_local_on_openai_network_error:
                LOGGER.warning(
                    "OpenAI embeddings unavailable (%s). Falling back to local embeddings.",
                    exc,
                )
                return self._generate_embeddings_local(texts)
            raise RuntimeError(
                "OpenAI embeddings failed due to network/DNS issue. "
                "Check connectivity to api.openai.com or enable local fallback."
            ) from exc

    def _generate_embeddings_local(self, texts: list[str]) -> list[list[float]]:
        model = self._get_model()
        vectors = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
        return vectors.tolist()
