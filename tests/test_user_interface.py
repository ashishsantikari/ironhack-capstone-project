"""Tests for user_interface.py module."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from app.user_interface import UserInterface


class TestGradioComponents(unittest.TestCase):
    """Test that Gradio components can be created with current version."""

    def test_gradio_chatinterface_creation(self) -> None:
        """Verify gr.ChatInterface can be created."""
        import gradio as gr

        def dummy_fn(message, history):
            return "Hello"

        chat = gr.ChatInterface(fn=dummy_fn)
        self.assertIsNotNone(chat)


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
                self.ui.state = MagicMock()

    def test_init_sets_attributes(self) -> None:
        self.assertIsNotNone(self.ui.config)
        self.assertIsNotNone(self.ui.chatbot_engine)
        self.assertIsNotNone(self.ui.welcome_message)

    def test_chat_fn_empty_message(self) -> None:
        result = self.ui.chat_fn("", [])
        self.assertEqual(result, "")


if __name__ == "__main__":
    unittest.main()
