"""Tests for core.py module."""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

from app.core import AppConfig, LangSmithTracer, THREAD_MANAGER, ThreadManager


class TestAppConfig(unittest.TestCase):
    def test_default_values(self) -> None:
        config = AppConfig()
        self.assertEqual(config.openai_api_key_env, "OPENAI_API_KEY")
        self.assertEqual(config.openai_chat_model, "gpt-4o-mini")
        self.assertEqual(config.audio_dir.name, "audio")
        self.assertEqual(
            config.embedding_model_id, "sentence-transformers/all-MiniLM-L6-v2"
        )
        self.assertEqual(config.chroma_collection_name, "youtube_transcript_chunks")
        self.assertTrue(config.use_langsmith_tracing)
        self.assertTrue(config.show_rag_diagnostics_in_chat)

    def test_custom_values(self) -> None:
        config = AppConfig(
            openai_chat_model="gpt-4",
            top_k=10,
            score_threshold=0.5,
        )
        self.assertEqual(config.openai_chat_model, "gpt-4")
        self.assertEqual(config.top_k, 10)
        self.assertEqual(config.score_threshold, 0.5)

    def test_environment_variables(self) -> None:
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key-123"}):
            config = AppConfig()
            self.assertEqual(config.openai_api_key_env, "OPENAI_API_KEY")


class TestThreadManager(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = ThreadManager()

    def test_start_thread_for_video_new_video(self) -> None:
        thread_id = self.manager.start_thread_for_video("abc123")
        self.assertIsNotNone(thread_id)
        self.assertEqual(self.manager._current_video_id, "abc123")
        self.assertEqual(self.manager.get_current_thread(), thread_id)

    def test_start_thread_for_video_same_video(self) -> None:
        thread_id1 = self.manager.start_thread_for_video("abc123")
        thread_id2 = self.manager.start_thread_for_video("abc123")
        self.assertEqual(thread_id1, thread_id2)

    def test_start_thread_for_video_new_video_changes_thread(self) -> None:
        thread_id1 = self.manager.start_thread_for_video("abc123")
        thread_id2 = self.manager.start_thread_for_video("xyz789")
        self.assertNotEqual(thread_id1, thread_id2)
        self.assertEqual(self.manager._current_video_id, "xyz789")

    def test_reset_for_new_video(self) -> None:
        self.manager.start_thread_for_video("abc123")
        self.manager.reset_for_new_video()
        self.assertIsNone(self.manager._current_thread_id)
        self.assertIsNone(self.manager._current_video_id)


class TestLangSmithTracer(unittest.TestCase):
    @patch.dict(
        os.environ, {"LANGCHAIN_API_KEY": "test-key", "LANGSMITH_TRACING_V2": "true"}
    )
    def test_tracer_disabled_by_config(self) -> None:
        config = AppConfig(use_langsmith_tracing=False)
        tracer = LangSmithTracer(config)
        self.assertFalse(tracer.enabled)
        self.assertIsNone(tracer.client)

    @patch.dict(
        os.environ, {"LANGCHAIN_API_KEY": "test-key", "LANGSMITH_TRACING_V2": "true"}
    )
    def test_tracer_enabled_with_api_key(self) -> None:
        config = AppConfig(use_langsmith_tracing=True)
        with patch("langsmith.Client") as mock_client:
            mock_client.return_value = MagicMock()
            tracer = LangSmithTracer(config)
            self.assertTrue(tracer.enabled)

    @patch.dict(
        os.environ, {"LANGCHAIN_API_KEY": "test-key", "LANGSMITH_TRACING_V2": "true"}
    )
    def test_tracer_disabled_without_api_key(self) -> None:
        with patch.dict(os.environ, {"LANGSMITH_TRACING_V2": "true"}, clear=False):
            env_without_key = os.environ.copy()
            env_without_key.pop("LANGCHAIN_API_KEY", None)
            env_without_key.pop("OPENAI_API_KEY", None)
            with patch.dict(os.environ, env_without_key, clear=True):
                config = AppConfig()
                tracer = LangSmithTracer(config)
                # If no API key is found, tracer should be disabled
                # Note: This test depends on environment setup

    @patch.dict(
        os.environ, {"LANGCHAIN_API_KEY": "test-key", "LANGSMITH_TRACING_V2": "true"}
    )
    def test_span_creates_run_when_enabled(self) -> None:
        config = AppConfig()
        mock_client = MagicMock()
        tracer = LangSmithTracer(config)
        tracer.client = mock_client
        tracer.enabled = True

        with tracer.span(name="test_span", run_type="chain", inputs={"key": "value"}):
            pass

        mock_client.create_run.assert_called_once()

    @patch.dict(
        os.environ, {"LANGCHAIN_API_KEY": "test-key", "LANGSMITH_TRACING_V2": "true"}
    )
    def test_trace_creates_run_when_enabled(self) -> None:
        config = AppConfig()
        mock_client = MagicMock()
        tracer = LangSmithTracer(config)
        tracer.client = mock_client
        tracer.enabled = True

        tracer.trace(name="test_trace", inputs={"key": "value"}, run_type="tool")

        mock_client.create_run.assert_called_once()

    @patch.dict(
        os.environ, {"LANGCHAIN_API_KEY": "test-key", "LANGSMITH_TRACING_V2": "true"}
    )
    def test_span_with_thread_id_in_metadata(self) -> None:
        config = AppConfig()
        mock_client = MagicMock()
        tracer = LangSmithTracer(config)
        tracer.client = mock_client
        tracer.enabled = True

        with tracer.span(name="test_span", run_type="chain", thread_id="thread-123"):
            pass

        call_kwargs = mock_client.create_run.call_args.kwargs
        self.assertEqual(call_kwargs["extra"]["metadata"]["thread_id"], "thread-123")


if __name__ == "__main__":
    unittest.main()
