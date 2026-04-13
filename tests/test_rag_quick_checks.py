"""Quick RAG health checks with lightweight mocks."""

from __future__ import annotations

import unittest
from pathlib import Path

from app.core import AppConfig, preprocess_text
from app.request_processor import RequestProcessor


class _FakeEmbeddings:
    def generate_embeddings(self, texts: list[str]) -> list[list[float]]:
        return [[0.11, 0.22] for _ in texts]

    def generate_question_embedding(self, question: str) -> list[float]:
        _ = question
        return [0.11, 0.22]


class _FakeVectorDB:
    def __init__(self, results: list[dict]):
        self._results = results

    def query(
        self, question_embedding: list[float], top_k: int, video_id: str | None = None
    ) -> list[dict]:
        _ = (question_embedding, top_k, video_id)
        return self._results


class _FakeLLM:
    def build_answer(self, question: str, contexts: list[str]) -> str:
        return f"ANSWER[{question}]::{contexts[0] if contexts else ''}"


class _NoopDownloader:
    pass


class _NoopAudioProcessor:
    pass


def _make_processor(
    *,
    results: list[dict],
    use_nearest_fallback: bool = True,
) -> RequestProcessor:
    config = AppConfig(
        use_langsmith_tracing=False,
        show_rag_diagnostics_in_chat=False,
        use_nearest_match_fallback=use_nearest_fallback,
        enforce_video_scope_guardrail=False,
    )
    processor = RequestProcessor(
        config=config,
        downloader=_NoopDownloader(),  # not used in these tests
        audio_processor=_NoopAudioProcessor(),  # not used in these tests
        embeddings=_FakeEmbeddings(),
        vector_db=_FakeVectorDB(results),
        llm=_FakeLLM(),
    )
    processor.current_audio_path = Path("data/audio/test_video.mp3")
    return processor


class TestRAGQuickChecks(unittest.TestCase):
    def test_preprocess_text_lowercases_and_keeps_tokens(self) -> None:
        cleaned = preprocess_text("What IS the Capital of France and why?")
        self.assertEqual(cleaned, "what is the capital of france and why")

    def test_threshold_match_returns_grounded_answer(self) -> None:
        processor = _make_processor(
            results=[
                {"text": "france capital paris", "score": 0.91, "metadata": {}},
                {"text": "unrelated", "score": 0.12, "metadata": {}},
            ],
            use_nearest_fallback=True,
        )

        answer = processor.process_question("What is the capital of France?")

        self.assertIn("ANSWER[What is the capital of France?]", answer)
        self.assertIsNotNone(processor.last_rag_diagnostics)
        self.assertTrue(processor.last_rag_diagnostics.augmentation_detected)
        self.assertFalse(processor.last_rag_diagnostics.nearest_fallback_used)

    def test_nearest_fallback_used_when_no_threshold_match(self) -> None:
        processor = _make_processor(
            results=[{"text": "best available context", "score": 0.21, "metadata": {}}],
            use_nearest_fallback=True,
        )

        answer = processor.process_question("Explain the key message.")

        self.assertIn("ANSWER[Explain the key message.]", answer)
        self.assertTrue(processor.last_rag_diagnostics.nearest_fallback_used)
        self.assertEqual(processor.last_rag_diagnostics.grounded_count, 1)

    def test_refusal_when_no_match_and_fallback_disabled(self) -> None:
        processor = _make_processor(
            results=[{"text": "weak context", "score": 0.18, "metadata": {}}],
            use_nearest_fallback=False,
        )

        answer = processor.process_question("Any details?")

        self.assertIn("cannot answer", answer.lower())
        self.assertFalse(processor.last_rag_diagnostics.augmentation_detected)
        self.assertFalse(processor.last_rag_diagnostics.nearest_fallback_used)


if __name__ == "__main__":
    unittest.main()
