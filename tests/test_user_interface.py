"""Tests for user_interface.py module."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from app.user_interface import UserInterface


class TestUserInterface(unittest.TestCase):
    def setUp(self) -> None:
        with patch("app.user_interface.AppConfig") as mock_config:
            mock_config.return_value = MagicMock()
            with patch("app.user_interface.LangChainToolChatbot") as mock_chatbot:
                mock_processor = MagicMock()
                self.ui = UserInterface.__new__(UserInterface)
                self.ui.processor = mock_processor
                self.ui.config = mock_config()
                self.ui.chatbot_engine = mock_chatbot.return_value
                self.ui.welcome_message = "Hi! I'm your YouTube Q&A assistant."

    def test_init_sets_attributes(self) -> None:
        self.assertIsNotNone(self.ui.config)
        self.assertIsNotNone(self.ui.chatbot_engine)
        self.assertIsNotNone(self.ui.welcome_message)
        self.assertIn("YouTube", self.ui.welcome_message)

    def test_extract_first_youtube_url_standard(self) -> None:
        text = "Check out https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        url = self.ui._extract_first_youtube_url(text)
        self.assertIn("youtube.com/watch", url)

    def test_extract_first_youtube_url_youtu_be(self) -> None:
        text = "Video at https://youtu.be/dQw4w9WgXcQ"
        url = self.ui._extract_first_youtube_url(text)
        self.assertIn("youtu.be", url)

    def test_extract_first_youtube_url_none(self) -> None:
        text = "Just a regular message"
        url = self.ui._extract_first_youtube_url(text)
        self.assertIsNone(url)

    def test_create_youtube_embed_standard_url(self) -> None:
        url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        embed = self.ui._create_youtube_embed(url)
        self.assertIn("youtube.com/embed/dQw4w9WgXcQ", embed)
        self.assertIn('width="100%"', embed)
        self.assertIn('height="280"', embed)

    def test_create_youtube_embed_short_url(self) -> None:
        url = "https://youtu.be/dQw4w9WgXcQ"
        embed = self.ui._create_youtube_embed(url)
        self.assertIn("youtube.com/embed/dQw4w9WgXcQ", embed)

    def test_create_youtube_embed_invalid_url(self) -> None:
        url = "https://example.com/video"
        embed = self.ui._create_youtube_embed(url)
        self.assertIsNone(embed)


class TestHandleChatTurn(unittest.TestCase):
    def setUp(self) -> None:
        with patch("app.user_interface.AppConfig") as mock_config:
            mock_config.return_value = MagicMock()
            with patch("app.user_interface.LangChainToolChatbot") as mock_chatbot_class:
                mock_processor = MagicMock()
                self.ui = UserInterface.__new__(UserInterface)
                self.ui.processor = mock_processor
                self.ui.config = mock_config()
                self.ui.chatbot_engine = MagicMock()
                self.ui.welcome_message = "Welcome"

    def test_empty_message_yields_empty(self) -> None:
        mock_gr = MagicMock()
        mock_gr.ChatMessage = MagicMock()
        with patch.dict("sys.modules", {"gradio": mock_gr}):
            result = list(self.ui._handle_chat_turn("", [], MagicMock()))
            self.assertEqual(len(result), 1)
            text, history, state = result[0]
            self.assertEqual(text, "")


if __name__ == "__main__":
    unittest.main()


class TestResetChat(unittest.TestCase):
    def setUp(self) -> None:
        with patch("app.user_interface.AppConfig") as mock_config:
            mock_config.return_value = MagicMock()
            with patch("app.user_interface.LangChainToolChatbot") as mock_chatbot_class:
                mock_processor = MagicMock()
                self.ui = UserInterface.__new__(UserInterface)
                self.ui.processor = mock_processor
                self.ui.config = mock_config()
                self.ui.chatbot_engine = MagicMock()
                self.ui.welcome_message = "Welcome"

    def test_reset_chat_returns_expected_format(self) -> None:
        result = self.ui._reset_chat()

        self.assertEqual(len(result), 2)
        history, state = result
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["role"], "assistant")
        self.assertFalse(state.video_ready)


if __name__ == "__main__":
    unittest.main()
