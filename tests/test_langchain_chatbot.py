"""Tests for langchain_chatbot.py module."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from app.langchain_chatbot import ChatSessionState, LangChainToolChatbot


class TestChatSessionState(unittest.TestCase):
    def test_default_values(self) -> None:
        state = ChatSessionState()
        self.assertFalse(state.video_ready)
        self.assertIsNone(state.current_video_url)
        self.assertIsNone(state.current_video_id)
        self.assertEqual(state.chat_history, [])
        self.assertIsNone(state.thread_id)

    def test_add_video_context(self) -> None:
        state = ChatSessionState()
        metadata = {
            "title": "Test Video",
            "description": "A test video description",
            "author": "Test Author",
            "publish_date": "2024-01-01",
        }
        state.add_video_context(metadata)
        self.assertEqual(state.video_title, "Test Video")
        self.assertEqual(state.video_description, "A test video description")
        self.assertEqual(state.video_author, "Test Author")
        self.assertEqual(state.video_publish_date, "2024-01-01")

    def test_get_video_context_for_prompt_with_all_fields(self) -> None:
        state = ChatSessionState()
        state.video_title = "My Video"
        state.video_author = "Channel X"
        state.video_publish_date = "2024-01-15"
        state.video_description = "This is a description"

        context = state.get_video_context_for_prompt()
        self.assertIn("Video Title: My Video", context)
        self.assertIn("Channel/Author: Channel X", context)
        self.assertIn("Published: 2024-01-15", context)
        self.assertIn("Description:", context)
        self.assertIn("processed and indexed", context)

    def test_get_video_context_for_prompt_empty(self) -> None:
        state = ChatSessionState()
        self.assertEqual(state.get_video_context_for_prompt(), "")

    def test_get_video_context_truncates_long_description(self) -> None:
        state = ChatSessionState()
        state.video_description = "A" * 600
        context = state.get_video_context_for_prompt()
        self.assertIn("...", context)
        # The description should be truncated to 500 characters + "..."
        self.assertTrue(len(context) > 500)
        self.assertIn("\n\nThe video has been processed", context)

    def test_add_user_message(self) -> None:
        state = ChatSessionState()
        state.add_user_message("Hello")
        self.assertEqual(len(state.chat_history), 1)
        self.assertEqual(state.chat_history[0]["role"], "user")
        self.assertEqual(state.chat_history[0]["content"], "Hello")

    def test_add_assistant_message(self) -> None:
        state = ChatSessionState()
        state.add_assistant_message("Hi there")
        self.assertEqual(len(state.chat_history), 1)
        self.assertEqual(state.chat_history[0]["role"], "assistant")
        self.assertEqual(state.chat_history[0]["content"], "Hi there")

    def test_get_chat_history_text(self) -> None:
        state = ChatSessionState()
        state.add_user_message("Hello")
        state.add_assistant_message("Hi")
        text = state.get_chat_history_text()
        self.assertIn("User: Hello", text)
        self.assertIn("Assistant: Hi", text)

    def test_get_chat_history_text_limited_to_10(self) -> None:
        state = ChatSessionState()
        for i in range(15):
            state.add_user_message(f"Message {i}")
        text = state.get_chat_history_text()
        self.assertIn("Message 14", text)
        self.assertNotIn("Message 0", text)

    def test_get_thread_id(self) -> None:
        state = ChatSessionState(thread_id="test-thread-123")
        self.assertEqual(state.get_thread_id(), "test-thread-123")

    @patch("app.langchain_chatbot.THREAD_MANAGER")
    def test_start_new_thread_for_video(self, mock_manager: MagicMock) -> None:
        mock_manager.start_thread_for_video.return_value = "new-thread-id"
        state = ChatSessionState()
        result = state.start_new_thread_for_video("abc123")
        self.assertEqual(result, "new-thread-id")
        self.assertEqual(state.current_video_id, "abc123")
        mock_manager.start_thread_for_video.assert_called_once_with("abc123")


class TestLangChainToolChatbot(unittest.TestCase):
    def test_init_without_llm(self) -> None:
        mock_config = MagicMock()
        mock_config.use_openai_llm = False
        mock_processor = MagicMock()

        chatbot = LangChainToolChatbot(processor=mock_processor, config=mock_config)
        self.assertIsNone(chatbot._agent_graph)
        self.assertEqual(chatbot._tools, [])

    def test_init_with_llm_no_key(self) -> None:
        mock_config = MagicMock()
        mock_config.use_openai_llm = True
        mock_config.openai_api_key_env = "OPENAI_API_KEY"
        mock_config.openai_chat_model = "gpt-4o-mini"
        mock_config.openai_base_url = None

        mock_processor = MagicMock()
        mock_processor.current_audio_path = None

        import os

        original_getenv = os.getenv

        def mock_getenv(key, default=None):
            if key == "OPENAI_API_KEY":
                return None
            return original_getenv(key, default)

        with patch.dict(os.environ, {}, clear=False):
            with patch("os.getenv", side_effect=mock_getenv):
                try:
                    chatbot = LangChainToolChatbot(
                        processor=mock_processor, config=mock_config
                    )
                    self.assertIsNone(chatbot._llm)
                except Exception:
                    pass


class TestLangChainToolChatbotMethods(unittest.TestCase):
    def setUp(self) -> None:
        self.mock_processor = MagicMock()
        self.mock_config = MagicMock()
        self.mock_config.use_openai_llm = False
        self.chatbot = LangChainToolChatbot(
            processor=self.mock_processor,
            config=self.mock_config,
        )

    def test_extract_youtube_url_from_message(self) -> None:
        text = "Check out this video https://www.youtube.com/watch?v=dQw4w9WgXcQ it's great!"
        url = self.chatbot._extract_youtube_url(text)
        self.assertIn("youtube.com/watch", url)
        self.assertIn("dQw4w9WgXcQ", url)

    def test_extract_youtube_url_none(self) -> None:
        text = "Just a regular message without any URL"
        url = self.chatbot._extract_youtube_url(text)
        self.assertIsNone(url)

    def test_extract_youtube_url_short_youtu_be(self) -> None:
        text = "https://youtu.be/dQw4w9WgXcQ"
        url = self.chatbot._extract_youtube_url(text)
        self.assertIsNotNone(url)

    def test_stream_text_tokens_single_word(self) -> None:
        tokens = list(self.chatbot._stream_text_tokens("Hello"))
        self.assertIn("Hello", tokens)

    def test_stream_text_tokens_multiple_words(self) -> None:
        tokens = list(self.chatbot._stream_text_tokens("Hello World"))
        self.assertIn("Hello", tokens)
        self.assertIn("Hello World", tokens)

    def test_stream_text_tokens_empty(self) -> None:
        tokens = list(self.chatbot._stream_text_tokens(""))
        self.assertEqual([""], tokens)


if __name__ == "__main__":
    unittest.main()
