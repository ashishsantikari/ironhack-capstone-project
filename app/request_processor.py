"""Request orchestration layer."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Generator

from app.audio_downloader import AudioDownloader
from app.audio_processor import AudioProcessor
from app.core import AppConfig, LOGGER, LangSmithTracer, RAGDiagnostics, preprocess_text
from app.llm_integration import LlmIntegration
from app.pipeline_tools import ToolRegistry, normalize_path_arg
from app.text_embeddings import TextEmbeddings
from app.vector_db import VectorDB


class RequestProcessor:
    """Coordinates the end-to-end request flow."""

    def __init__(
        self,
        config: AppConfig,
        downloader: AudioDownloader,
        audio_processor: AudioProcessor,
        embeddings: TextEmbeddings,
        vector_db: VectorDB,
        llm: LlmIntegration,
    ) -> None:
        self.config = config
        self.downloader = downloader
        self.audio_processor = audio_processor
        self.embeddings = embeddings
        self.vector_db = vector_db
        self.llm = llm
        self.current_youtube_url: str | None = None
        self.current_audio_path: Path | None = None
        self.current_clean_audio_path: Path | None = None
        self.current_video_metadata: dict[str, Any] = {}
        self.current_transcript_words: list[dict[str, Any]] = []
        self.current_transcript_chunks: list[dict[str, Any]] = []
        self.last_rag_diagnostics: RAGDiagnostics | None = None
        self.last_retrieved_items: list[dict[str, Any]] = []
        self.last_grounded_items: list[dict[str, Any]] = []
        self._lemmatize_chain: Any | None = None
        self._lemmatize_chain_ready = False
        self._thread_id: str | None = None
        self.tracer = LangSmithTracer(config=self.config)
        self.tools = self._build_tools()

    def set_thread_id(self, thread_id: str) -> None:
        """Set the thread ID for LangSmith tracing."""
        self._thread_id = thread_id
        self.downloader.set_thread_id(thread_id)

    def get_thread_id(self) -> str | None:
        """Get the current thread ID."""
        return self._thread_id

    def _build_tools(self) -> ToolRegistry:
        tools = ToolRegistry()
        tools.register(
            "validate_youtube_video",
            lambda youtube_url: self.validate_youtube_video(youtube_url),
        )
        tools.register(
            "get_video_id",
            lambda youtube_url: self.downloader.get_video_id(youtube_url),
        )
        tools.register(
            "get_video_metadata",
            lambda youtube_url: self.downloader.get_video_metadata(youtube_url),
        )
        tools.register(
            "find_downloaded_audio",
            lambda video_id: self.downloader.find_downloaded_audio(video_id),
        )
        tools.register(
            "is_video_processed",
            lambda video_id: self.downloader.is_video_processed(video_id),
        )
        tools.register(
            "has_embeddings_for_video",
            lambda video_id: self.vector_db.has_embeddings_for_video(video_id),
        )
        tools.register(
            "download_audio", lambda youtube_url: self.downloader.download(youtube_url)
        )
        tools.register(
            "process_audio",
            lambda audio_path: self.process_audio(normalize_path_arg(audio_path)),
        )
        tools.register(
            "generate_content_embeddings",
            lambda texts: self.embeddings.generate_content_embeddings(texts),
        )
        tools.register(
            "upsert_transcript_chunks",
            lambda chunks: self.vector_db.upsert_transcript_chunks(chunks),
        )
        tools.register(
            "generate_question_embedding",
            lambda question: self.embeddings.generate_question_embedding(question),
        )
        tools.register(
            "retrieve_chunks",
            lambda question_embedding, top_k, video_id: self.vector_db.query(
                question_embedding=question_embedding,
                top_k=top_k,
                video_id=video_id,
            ),
        )
        tools.register(
            "build_answer",
            lambda question, contexts: self.llm.build_answer(
                question=question, contexts=contexts
            ),
        )
        return tools

    def validate_youtube_video(self, youtube_url: str) -> dict[str, Any]:
        """Validates URL format and checks whether YouTube video metadata is accessible."""
        try:
            from app.cache import CacheClient

            cache = CacheClient(self.config, use_shared=True)
            cached = cache.get(f"validate:{youtube_url}")
            if cached is not None:
                return cached
        except Exception:
            pass

        try:
            video_id = self.downloader.get_video_id(youtube_url)
            metadata = self.downloader.get_video_metadata(youtube_url)
            title = str(metadata.get("title", "")).strip()
            has_title = bool(title)
            result = {
                "valid": has_title,
                "video_id": video_id,
                "title": title,
                "author": str(metadata.get("author", "")),
                "reason": "" if has_title else "Video metadata did not return a title.",
            }

            try:
                from app.cache import CacheClient

                cache = CacheClient(self.config, use_shared=True)
                cache.set(f"validate:{youtube_url}", result, ttl=86400)
            except Exception:
                pass

            return result
        except Exception as exc:
            return {
                "valid": False,
                "video_id": "",
                "title": "",
                "author": "",
                "reason": str(exc),
            }

    def process_video(self, youtube_url: str) -> None:
        for _ in self.process_video_with_progress(youtube_url):
            pass

    def process_video_with_progress(
        self, youtube_url: str
    ) -> Generator[dict[str, Any], None, None]:
        start_ts = time.perf_counter()

        def event(stage: str, message: str) -> dict[str, Any]:
            return {
                "stage": stage,
                "message": message,
                "elapsed_s": round(time.perf_counter() - start_ts, 2),
            }

        with self.tracer.span(
            name="process_video",
            run_type="chain",
            inputs={"youtube_url": youtube_url},
            tags=["ingestion"],
            thread_id=self._thread_id,
        ) as run:
            video_id = self.tools.call("get_video_id", youtube_url=youtube_url)
            self.current_video_metadata = self.tools.call(
                "get_video_metadata", youtube_url=youtube_url
            )
            yield event("metadata", "Fetched YouTube metadata.")
            existing_audio = self.tools.call("find_downloaded_audio", video_id=video_id)
            has_embeddings = self.tools.call(
                "has_embeddings_for_video", video_id=video_id
            )

            if existing_audio is not None and has_embeddings:
                self.current_audio_path = existing_audio
                self.current_youtube_url = youtube_url
                run.set_outputs(
                    {
                        "video_id": video_id,
                        "skipped_ingestion": True,
                        "reason": "audio_and_embeddings_already_exist",
                        "audio_path": str(existing_audio),
                    }
                )
                yield event(
                    "done",
                    "Video already indexed. Reusing cached audio and embeddings.",
                )
                return

            if existing_audio is not None:
                self.current_audio_path = existing_audio
                yield event("download", "Reusing previously downloaded audio.")
            else:
                yield event("download", "Downloading audio from YouTube.")
                self.current_audio_path = self.tools.call(
                    "download_audio", youtube_url=youtube_url
                )
            yield event(
                "download_done", "Audio is ready. Starting cleanup and transcription."
            )
            self.current_transcript_chunks = self.tools.call(
                "process_audio", audio_path=self.current_audio_path
            )
            yield event(
                "transcript_done",
                f"Transcription complete with {len(self.current_transcript_chunks)} chunks.",
            )

            enriched_chunks: list[dict[str, Any]] = []
            for chunk in self.current_transcript_chunks:
                text = str(chunk.get("text", "")).strip()
                if not text:
                    continue
                enriched = dict(chunk)
                enriched["video_id"] = self.current_audio_path.stem
                enriched["source_audio"] = str(self.current_audio_path)
                enriched["youtube_url"] = youtube_url
                enriched_chunks.append(enriched)

            metadata_chunk = self._build_video_metadata_chunk(
                video_id=self.current_audio_path.stem,
                youtube_url=youtube_url,
                source_audio=str(self.current_audio_path),
                metadata=self.current_video_metadata,
                base_chunk_id=len(enriched_chunks),
            )
            if metadata_chunk:
                enriched_chunks.append(metadata_chunk)

            yield event(
                "embedding", "Generating embeddings and indexing in vector database."
            )
            embeddable_chunks: list[dict[str, Any]] = []
            chunk_texts: list[str] = []
            for chunk in enriched_chunks:
                text = str(chunk.get("text", "")).strip()
                if not text:
                    continue
                embedding_text = self._lemmatize_for_embedding(text)
                if not embedding_text:
                    continue
                chunk["embedding_text"] = embedding_text
                embeddable_chunks.append(chunk)
                chunk_texts.append(embedding_text)

            chunk_embeddings = self.tools.call(
                "generate_content_embeddings", texts=chunk_texts
            )
            for chunk, embedding in zip(embeddable_chunks, chunk_embeddings):
                chunk["embedding"] = embedding

            self.tools.call("upsert_transcript_chunks", chunks=enriched_chunks)
            self.current_youtube_url = youtube_url
            run.set_outputs(
                {
                    "video_id": self.current_audio_path.stem,
                    "skipped_ingestion": False,
                    "transcript_chunk_count": len(self.current_transcript_chunks),
                    "video_metadata_embedded": bool(metadata_chunk),
                    "embedded_chunk_count": len(enriched_chunks),
                }
            )
            yield event("done", "Video is ready. You can ask questions now.")

    def download_audio(self, youtube_url: str) -> Path:
        return self.downloader.download(youtube_url)

    def process_audio(self, audio_path: Path) -> list[dict[str, Any]]:
        transcript_path = (
            self.config.transcripts_dir / f"{audio_path.stem}_transcript.json"
        )
        cached_payload = self._load_cached_transcript_payload(
            transcript_path, audio_path
        )
        if cached_payload is not None:
            self.current_clean_audio_path = Path(
                str(cached_payload.get("clean_audio", ""))
            )
            if (
                self.current_clean_audio_path
                and not self.current_clean_audio_path.exists()
            ):
                self.current_clean_audio_path = None
            self.current_transcript_words = list(cached_payload.get("words", []))
            self.current_transcript_chunks = list(cached_payload.get("chunks", []))
            LOGGER.info(
                "Reusing cached transcript for %s with %s chunk(s).",
                audio_path.name,
                len(self.current_transcript_chunks),
            )
            return self.current_transcript_chunks

        self.current_clean_audio_path = self.audio_processor.clean_audio(audio_path)
        self.current_transcript_words = self.audio_processor.transcribe_audio_file(
            self.current_clean_audio_path
        )
        self.current_transcript_chunks = self.audio_processor.chunk_audio(
            self.current_transcript_words
        )

        transcript_payload = {
            "source_audio": str(audio_path),
            "clean_audio": str(self.current_clean_audio_path),
            "video_metadata": self.current_video_metadata,
            "words": self.current_transcript_words,
            "chunks": self.current_transcript_chunks,
        }
        transcript_path.write_text(
            json.dumps(transcript_payload, indent=2), encoding="utf-8"
        )
        return self.current_transcript_chunks

    def _load_cached_transcript_payload(
        self,
        transcript_path: Path,
        audio_path: Path,
    ) -> dict[str, Any] | None:
        if not transcript_path.exists():
            return None
        try:
            payload = json.loads(transcript_path.read_text(encoding="utf-8"))
        except Exception:
            return None
        source_audio = str(payload.get("source_audio", "")).strip()
        words = payload.get("words", [])
        chunks = payload.get("chunks", [])
        if source_audio != str(audio_path):
            return None
        if not isinstance(words, list) or not isinstance(chunks, list):
            return None
        if not chunks:
            return None
        return payload

    def _get_lemmatize_chain(self) -> Any | None:
        if self._lemmatize_chain_ready:
            return self._lemmatize_chain

        self._lemmatize_chain_ready = True
        try:
            import nltk
            from langchain_core.runnables import RunnableLambda
            from nltk.stem import WordNetLemmatizer
        except ModuleNotFoundError:
            LOGGER.warning(
                "Lemmatization dependencies unavailable. "
                "Install with: pip install nltk langchain. Falling back to basic preprocessing."
            )
            self._lemmatize_chain = None
            return self._lemmatize_chain

        try:
            nltk.data.find("corpora/wordnet")
        except LookupError:
            try:
                nltk.download("wordnet", quiet=True)
                nltk.download("omw-1.4", quiet=True)
            except Exception as exc:
                LOGGER.warning(
                    "Could not download NLTK lemmatization resources (%s). "
                    "Falling back to basic preprocessing.",
                    exc,
                )
                self._lemmatize_chain = None
                return self._lemmatize_chain

        lemmatizer = WordNetLemmatizer()

        def _lemmatize_text(text: str) -> str:
            normalized = preprocess_text(text)
            if not normalized:
                return ""
            lemmas: list[str] = []
            for token in normalized.split():
                lemma = lemmatizer.lemmatize(token)
                lemma = lemmatizer.lemmatize(lemma, pos="v")
                lemma = lemmatizer.lemmatize(lemma, pos="a")
                lemmas.append(lemma)
            return " ".join(lemmas).strip()

        self._lemmatize_chain = RunnableLambda(_lemmatize_text)
        return self._lemmatize_chain

    def _lemmatize_for_embedding(self, text: str) -> str:
        chain = self._get_lemmatize_chain()
        if chain is None:
            return preprocess_text(text)
        try:
            lemmatized = str(chain.invoke(text)).strip()
        except Exception as exc:
            LOGGER.warning(
                "Chunk lemmatization failed (%s). Falling back to basic preprocessing.",
                exc,
            )
            return preprocess_text(text)
        return lemmatized or preprocess_text(text)

    def _build_video_metadata_chunk(
        self,
        *,
        video_id: str,
        youtube_url: str,
        source_audio: str,
        metadata: dict[str, Any],
        base_chunk_id: int,
    ) -> dict[str, Any] | None:
        title = str(metadata.get("title", "")).strip()
        description = str(metadata.get("description", "")).strip()
        author = str(metadata.get("author", "")).strip()
        publish_date = str(metadata.get("publish_date", "")).strip()
        keywords = metadata.get("keywords", []) or []
        views = int(metadata.get("views", 0) or 0)
        length_seconds = int(metadata.get("length_seconds", 0) or 0)

        metadata_text_parts = [
            f"title: {title}" if title else "",
            f"author: {author}" if author else "",
            f"publish_date: {publish_date}" if publish_date else "",
            f"duration_seconds: {length_seconds}" if length_seconds else "",
            f"views: {views}" if views else "",
            f"keywords: {', '.join([str(k) for k in keywords if str(k).strip()])}"
            if keywords
            else "",
            f"description: {description}" if description else "",
        ]
        metadata_text = " | ".join(
            [part for part in metadata_text_parts if part]
        ).strip()
        if not metadata_text:
            return None

        return {
            "chunk_id": base_chunk_id,
            "text": metadata_text,
            "start": 0.0,
            "end": 0.0,
            "word_count": len(metadata_text.split()),
            "video_id": video_id,
            "source_audio": source_audio,
            "youtube_url": youtube_url,
            "chunk_type": "video_metadata",
        }

    def process_question(self, ques: str, show_video: bool = False) -> str:
        question = ques.strip()
        if not question:
            return "Please ask a non-empty question."
        if self.current_audio_path is None:
            return "Please provide a YouTube URL first so I can ground answers in its transcript."

        with self.tracer.span(
            name="process_question",
            run_type="chain",
            inputs={"question": question, "video_id": self.current_audio_path.stem},
            tags=["rag", "question"],
            thread_id=self._thread_id,
        ) as run:
            question_for_retrieval = preprocess_text(question)
            if not question_for_retrieval:
                return "Please ask a more specific question with meaningful keywords."
            question_embedding = self.tools.call(
                "generate_question_embedding",
                question=question_for_retrieval,
            )
            if not question_embedding:
                return "I could not generate an embedding for your question."

            retrieved = self.tools.call(
                "retrieve_chunks",
                question_embedding=question_embedding,
                top_k=self.config.top_k,
                video_id=self.current_audio_path.stem,
            )
            self.last_retrieved_items = retrieved
            grounded = [
                item
                for item in retrieved
                if float(item.get("score", 0.0)) >= self.config.score_threshold
            ]
            self.last_grounded_items = grounded
            top_score = max(
                [float(item.get("score", 0.0)) for item in retrieved], default=0.0
            )

            diagnostics = RAGDiagnostics(
                question=question_for_retrieval,
                retrieval_attempted=True,
                retrieval_detected=len(retrieved) > 0,
                augmentation_detected=len(grounded) > 0,
                llm_called=len(grounded) > 0,
                retrieved_count=len(retrieved),
                grounded_count=len(grounded),
                nearest_fallback_used=False,
                guardrail_blocked=False,
                top_score=top_score,
                threshold=self.config.score_threshold,
                top_k=self.config.top_k,
            )
            self.last_rag_diagnostics = diagnostics
            run.add_metadata({"rag": diagnostics.to_dict()})

            if self.config.enforce_video_scope_guardrail and top_score < float(
                self.config.guardrail_min_relevance_score
            ):
                diagnostics.guardrail_blocked = True
                diagnostics.augmentation_detected = False
                diagnostics.llm_called = False
                diagnostics.grounded_count = 0
                self.last_rag_diagnostics = diagnostics
                refusal = (
                    "I can only answer questions that are related to the provided YouTube video. "
                    "Please ask something specific about this video."
                )
                run.set_outputs(
                    {
                        "answer_type": "guardrail_refusal",
                        "guardrail_reason": "question_out_of_video_scope",
                        "rag_diagnostics": diagnostics.to_dict(),
                    }
                )
                if self.config.show_rag_diagnostics_in_chat:
                    return f"{refusal}\n\n[RAG] {json.dumps(diagnostics.to_dict())}"
                return refusal

            if not grounded:
                if self.config.use_nearest_match_fallback and retrieved:
                    grounded = [retrieved[0]]
                    self.last_grounded_items = grounded
                    diagnostics.augmentation_detected = True
                    diagnostics.llm_called = True
                    diagnostics.grounded_count = 1
                    diagnostics.nearest_fallback_used = True
                    self.last_rag_diagnostics = diagnostics
                    run.add_metadata({"rag": diagnostics.to_dict()})
                else:
                    refusal = (
                        "I am sorry, I cannot answer that from this video because no grounded match "
                        f"was found above the {int(self.config.score_threshold * 100)}% threshold."
                    )
                    run.set_outputs(
                        {
                            "answer_type": "refusal",
                            "rag_diagnostics": diagnostics.to_dict(),
                        }
                    )
                    if self.config.show_rag_diagnostics_in_chat:
                        return f"{refusal}\n\n[RAG] {json.dumps(diagnostics.to_dict())}"
                    return refusal

            if diagnostics.nearest_fallback_used:
                LOGGER.info("Using nearest-match fallback for retrieval.")

            contexts = self._build_llm_contexts_from_retrieval(grounded)
            answer = self.tools.call(
                "build_answer", question=question, contexts=contexts
            )
            run.set_outputs(
                {
                    "answer_type": "grounded_answer",
                    "context_count": len(contexts),
                    "rag_diagnostics": diagnostics.to_dict(),
                }
            )

            chunks = []
            for idx, item in enumerate(grounded):
                metadata = item.get("metadata", {}) or {}
                start = float(metadata.get("start", 0.0) or 0.0)
                end = float(metadata.get("end", start) or start)
                youtube_url = str(
                    metadata.get("youtube_url", self.current_youtube_url or "")
                ).strip()
                timestamped_url = self._build_timestamped_youtube_url(
                    youtube_url, start
                )
                chunks.append(
                    {
                        "text": item.get("text", ""),
                        "start_seconds": int(start),
                        "end_seconds": int(end),
                        "score": item.get("score", 0.0),
                        "youtube_url": youtube_url,
                        "timestamped_url": timestamped_url,
                    }
                )

            response = {
                "answer": answer,
                "video_url": self.current_youtube_url,
                "video_timestamp": chunks[0].get("start_seconds", 0) if chunks else 0,
                "show_video": show_video,
                "chunks": chunks,
                "diagnostics": diagnostics.to_dict()
                if self.config.show_rag_diagnostics_in_chat
                else None,
            }
            return json.dumps(response)

    def answer_to_question(self, ans: str) -> str:
        return ans

    def _build_llm_contexts_from_retrieval(
        self, items: list[dict[str, Any]]
    ) -> list[str]:
        contexts: list[str] = []
        for idx, item in enumerate(items):
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            metadata = item.get("metadata", {}) or {}
            start = float(metadata.get("start", 0.0) or 0.0)
            end = float(metadata.get("end", start) or start)
            chunk_type = str(metadata.get("chunk_type", "transcript"))
            youtube_url = str(
                metadata.get("youtube_url", self.current_youtube_url or "")
            ).strip()
            timestamp_url = self._build_timestamped_youtube_url(youtube_url, start)
            score = float(item.get("score", 0.0) or 0.0)
            contexts.append(
                (
                    f"Context {idx + 1}:\n"
                    f"text: {text}\n"
                    f"score: {score:.3f}\n"
                    f"metadata.start_seconds: {int(start)}\n"
                    f"metadata.end_seconds: {int(end)}\n"
                    f"metadata.chunk_type: {chunk_type}\n"
                    f"metadata.youtube_url: {youtube_url}\n"
                    f"metadata.timestamped_url: {timestamp_url}"
                )
            )
        return contexts

    def _build_timestamped_youtube_url(
        self, youtube_url: str, start_seconds: float
    ) -> str:
        url = youtube_url.strip()
        if not url:
            return ""
        url = self._strip_playlist_from_url(url)
        seconds = max(0, int(start_seconds))
        separator = "&" if "?" in url else "?"
        if "t=" in url:
            return url
        return f"{url}{separator}t={seconds}s"

    def _strip_playlist_from_url(self, url: str) -> str:
        """Remove playlist parameters from YouTube URL."""
        from urllib.parse import parse_qs, urlparse

        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)
        query_params.pop("list", None)
        query_params.pop("index", None)
        new_query = "&".join(f"{k}={v[0]}" for k, v in query_params.items())
        if new_query:
            return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{new_query}"
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
