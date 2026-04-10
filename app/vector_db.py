"""Vector database layer."""

from __future__ import annotations

import hashlib
from typing import Any

from app.core import AppConfig, LOGGER


class VectorDB:
    """Implementation to vector database connection."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.chroma_dir.mkdir(parents=True, exist_ok=True)
        self._client: Any | None = None
        self._collection: Any | None = None
        self._collection_name = self._resolve_collection_name()

    def _resolve_collection_name(self) -> str:
        base = self.config.chroma_collection_name
        backend = "openai" if self.config.use_openai_embeddings else "local"
        model_id = (
            self.config.openai_embedding_model
            if self.config.use_openai_embeddings
            else self.config.embedding_model_id
        )
        model_fingerprint = hashlib.sha1(model_id.encode("utf-8")).hexdigest()[:10]
        name = f"{base}_{backend}_{model_fingerprint}"
        # Keep only safe chars expected by Chroma collection naming.
        safe = "".join(ch if (ch.isalnum() or ch in {"_", "-"}) else "_" for ch in name)
        return safe[:63]

    def connect(self) -> None:
        if self._collection is not None:
            return
        try:
            import chromadb
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency 'chromadb'. Install it with: pip install chromadb") from exc

        self._client = chromadb.PersistentClient(path=str(self.config.chroma_dir))
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        LOGGER.info("Using Chroma collection: %s", self._collection_name)

    def reset_collection(self) -> None:
        self.connect()
        if self._client is None:
            raise RuntimeError("Vector DB client is not initialized.")
        self._client.delete_collection(name=self._collection_name)
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        LOGGER.warning(
            "Chroma collection '%s' was reset due to embedding dimension mismatch.",
            self._collection_name,
        )

    def upsert_transcript_chunks(self, chunks: list[dict[str, Any]]) -> None:
        self.connect()
        if self._collection is None:
            raise RuntimeError("Vector DB collection is not initialized.")
        if not chunks:
            return

        ids: list[str] = []
        documents: list[str] = []
        embeddings: list[list[float]] = []
        metadatas: list[dict[str, Any]] = []

        for chunk in chunks:
            embedding = chunk.get("embedding")
            text = str(chunk.get("text", "")).strip()
            if not text or not isinstance(embedding, list):
                continue
            chunk_id = int(chunk.get("chunk_id", 0))
            video_id = str(chunk.get("video_id", "unknown_video"))
            ids.append(f"{video_id}_chunk_{chunk_id}")
            documents.append(text)
            embeddings.append(embedding)
            metadatas.append(
                {
                    "video_id": video_id,
                    "start": float(chunk.get("start", 0.0)),
                    "end": float(chunk.get("end", 0.0)),
                    "word_count": int(chunk.get("word_count", 0)),
                    "source_audio": str(chunk.get("source_audio", "")),
                    "youtube_url": str(chunk.get("youtube_url", "")),
                    "chunk_type": str(chunk.get("chunk_type", "transcript")),
                }
            )

        if not ids:
            return

        try:
            self._collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )
        except Exception as exc:
            message = str(exc).lower()
            mismatch = (
                "dimension" in message
                and ("expecting embedding" in message or "expected" in message)
            )
            if not mismatch:
                raise
            self.reset_collection()
            if self._collection is None:
                raise RuntimeError("Vector DB collection is not initialized after reset.") from exc
            self._collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )

    def query(
        self,
        question_embedding: list[float],
        top_k: int,
        video_id: str | None = None,
    ) -> list[dict[str, Any]]:
        self.connect()
        if self._collection is None:
            raise RuntimeError("Vector DB collection is not initialized.")

        query_kwargs: dict[str, Any] = {
            "query_embeddings": [question_embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if video_id:
            query_kwargs["where"] = {"video_id": video_id}

        try:
            result = self._collection.query(**query_kwargs)
        except Exception as exc:
            message = str(exc).lower()
            mismatch = (
                "dimension" in message
                and ("expecting embedding" in message or "expected" in message)
            )
            if mismatch:
                LOGGER.warning(
                    "Embedding dimension mismatch during query in collection '%s'. "
                    "Returning no results for this embedding backend/model.",
                    self._collection_name,
                )
                return []
            raise
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]

        items: list[dict[str, Any]] = []
        for doc, metadata, distance in zip(documents, metadatas, distances):
            similarity = max(0.0, 1.0 - float(distance))
            items.append(
                {
                    "text": str(doc),
                    "metadata": metadata or {},
                    "score": similarity,
                }
            )
        return items

    def has_embeddings_for_video(self, video_id: str) -> bool:
        self.connect()
        if self._collection is None:
            raise RuntimeError("Vector DB collection is not initialized.")
        result = self._collection.get(
            where={"video_id": video_id},
            limit=1,
            include=[],
        )
        ids = result.get("ids", [])
        return len(ids) > 0
