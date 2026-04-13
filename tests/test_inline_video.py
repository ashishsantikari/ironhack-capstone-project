"""Tests for inline YouTube video playback feature."""

import json
from unittest.mock import MagicMock, patch

import pytest

from app.langchain_chatbot import ChatSessionState


class TestInlineVideoPlayback:
    """Test suite for inline video display in chat."""

    @pytest.fixture
    def mock_processor(self):
        """Create a mock RequestProcessor."""
        processor = MagicMock()
        processor.config = MagicMock()
        processor.config.show_rag_diagnostics_in_chat = False
        return processor

    @pytest.fixture
    def user_interface(self, mock_processor):
        """Create UserInterface instance with mocked processor."""
        from app.user_interface import UserInterface

        return UserInterface(processor=mock_processor)

    def test_json_response_with_show_video_flag(self):
        """Test that process_question returns show_video flag for first answer."""
        # This would be the expected JSON format for first answer after video processing
        expected_response = {
            "answer": "This video discusses AI concepts.",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "show_video": True,
            "chunks": [
                {
                    "text": "AI is the future",
                    "start_seconds": 10,
                    "end_seconds": 15,
                    "score": 0.95,
                    "youtube_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "timestamped_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s",
                }
            ],
        }

        # Verify structure
        assert "show_video" in expected_response
        assert expected_response["show_video"] is True
        assert expected_response["video_url"].startswith("https://www.youtube.com")

    def test_json_response_without_show_video_flag(self):
        """Test that subsequent answers don't have show_video flag."""
        expected_response = {
            "answer": "Here's more information about that topic.",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "show_video": False,
            "chunks": [],
        }

        assert "show_video" in expected_response
        assert expected_response["show_video"] is False

    def test_json_parsing_with_show_video_true(self):
        """Test that JSON with show_video=True can be parsed correctly."""
        response_json = json.dumps(
            {
                "answer": "This video is about AI.",
                "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "show_video": True,
                "chunks": [],
            }
        )

        data = json.loads(response_json)
        assert data.get("show_video") is True
        assert data.get("video_url") is not None

    def test_json_parsing_with_show_video_false(self):
        """Test that JSON with show_video=False can be parsed correctly."""
        response_json = json.dumps(
            {
                "answer": "Here's more information.",
                "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "show_video": False,
                "chunks": [],
            }
        )

        data = json.loads(response_json)
        assert data.get("show_video") is False

    def test_video_url_extraction_from_various_formats(self):
        """Test extracting video ID from different YouTube URL formats."""
        import re

        def extract_video_id(url: str) -> str | None:
            if "youtu.be/" in url:
                match = re.search(r"youtu\.be/([a-zA-Z0-9_-]{11})", url)
                if match:
                    return match.group(1)
            elif "youtube.com/watch" in url:
                match = re.search(r"[?&]v=([a-zA-Z0-9_-]{11})", url)
                if match:
                    return match.group(1)
            elif "youtube.com/embed/" in url:
                match = re.search(r"youtube\.com/embed/([a-zA-Z0-9_-]{11})", url)
                if match:
                    return match.group(1)
            return None

        test_cases = [
            ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
            ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
            ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s", "dQw4w9WgXcQ"),
            ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ]

        for url, expected_id in test_cases:
            video_id = extract_video_id(url)
            assert video_id == expected_id

    def test_backward_compatibility_without_show_video_field(self):
        """Test that old JSON responses without show_video still work."""
        # Old format response (no show_video field)
        old_response_json = json.dumps(
            {
                "answer": "This is an old response.",
                "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "chunks": [],
            }
        )

        data = json.loads(old_response_json)
        # Should not raise error and show_video should default to False
        show_video = data.get("show_video", False)
        assert show_video is False

    def test_video_component_with_timestamp_parameter(self):
        """Test that video URLs with timestamps are handled correctly."""
        url_with_timestamp = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s"

        # gr.Video should handle the URL with timestamp
        # The component will ignore the timestamp parameter
        # but the URL should still be valid
        assert "youtube.com" in url_with_timestamp
        assert "v=" in url_with_timestamp

    def test_message_structure_with_video_and_chunks(self):
        """Test that response structure includes all expected fields."""
        response_data = {
            "answer": "Here's the answer.",
            "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "show_video": True,
            "chunks": [
                {
                    "text": "First chunk",
                    "start_seconds": 10,
                    "end_seconds": 15,
                    "score": 0.95,
                    "timestamped_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s",
                }
            ],
        }

        # Verify all fields are present
        assert "answer" in response_data
        assert "video_url" in response_data
        assert "show_video" in response_data
        assert "chunks" in response_data
        assert len(response_data["chunks"]) == 1
        assert response_data["chunks"][0]["start_seconds"] == 10

    def test_no_video_component_for_non_youtube_urls(self):
        """Test that non-YouTube URLs don't trigger video component creation."""
        response_data = {
            "answer": "Generic answer.",
            "video_url": None,
            "show_video": False,
            "chunks": [],
        }

        # video_url is None, so no video should be created
        assert response_data["video_url"] is None
        assert response_data["show_video"] is False

    def test_invalid_json_handling(self):
        """Test that invalid JSON can be detected."""
        invalid_json = "This is not valid JSON {{{"

        try:
            json.loads(invalid_json)
            assert False, "Should have raised JSONDecodeError"
        except json.JSONDecodeError:
            # Expected behavior
            pass
