"""YouTube download and metadata layer."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.core import AppConfig


class AudioDownloader:
    """Downloads audio from YouTube and fetches video metadata."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.audio_dir.mkdir(parents=True, exist_ok=True)

    def download(self, youtube_url: str) -> Path:
        yt = self._get_youtube_object(youtube_url)
        audio_stream = (
            yt.streams.filter(only_audio=True)
            .order_by("abr")
            .desc()
            .first()
        )
        if audio_stream is None:
            raise RuntimeError("No audio stream found for this YouTube video.")

        video_id = self._extract_video_id(youtube_url)
        file_name = f"{video_id}.{audio_stream.subtype}"
        downloaded_path = audio_stream.download(
            output_path=str(self.config.audio_dir),
            filename=file_name,
        )
        return Path(downloaded_path)

    def get_video_metadata(self, youtube_url: str) -> dict[str, Any]:
        yt = self._get_youtube_object(youtube_url)
        publish_date = getattr(yt, "publish_date", None)
        return {
            "video_id": self._extract_video_id(youtube_url),
            "title": str(getattr(yt, "title", "") or ""),
            "description": str(getattr(yt, "description", "") or ""),
            "author": str(getattr(yt, "author", "") or ""),
            "length_seconds": int(getattr(yt, "length", 0) or 0),
            "views": int(getattr(yt, "views", 0) or 0),
            "publish_date": publish_date.isoformat() if publish_date else "",
            "keywords": list(getattr(yt, "keywords", []) or []),
            "youtube_url": youtube_url,
        }

    def get_video_id(self, youtube_url: str) -> str:
        if not self._is_valid_youtube_url(youtube_url):
            raise ValueError("Invalid YouTube URL. Please provide a valid youtube.com or youtu.be link.")
        return self._extract_video_id(youtube_url)

    def find_downloaded_audio(self, video_id: str) -> Path | None:
        candidates = sorted(self.config.audio_dir.glob(f"{video_id}.*"))
        for candidate in candidates:
            if candidate.is_file() and "_cleaned" not in candidate.stem:
                return candidate
        return None

    def _is_valid_youtube_url(self, url: str) -> bool:
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        allowed_hosts = {
            "youtube.com",
            "www.youtube.com",
            "m.youtube.com",
            "youtu.be",
            "www.youtu.be",
        }
        return parsed.scheme in {"http", "https"} and host in allowed_hosts

    def _extract_video_id(self, url: str) -> str:
        parsed = urlparse(url)
        host = parsed.netloc.lower()

        if "youtu.be" in host:
            video_id = parsed.path.lstrip("/")
            if not video_id:
                raise ValueError("Could not extract video id from youtu.be URL.")
            return video_id

        query = parse_qs(parsed.query)
        video_ids = query.get("v", [])
        if not video_ids or not video_ids[0]:
            raise ValueError("Could not extract video id from youtube.com URL.")
        return video_ids[0]

    def _get_youtube_object(self, youtube_url: str) -> Any:
        try:
            from pytubefix import YouTube
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependency 'pytubefix'. Install it with: pip install pytubefix"
            ) from exc

        if not self._is_valid_youtube_url(youtube_url):
            raise ValueError("Invalid YouTube URL. Please provide a valid youtube.com or youtu.be link.")

        return YouTube(youtube_url)
