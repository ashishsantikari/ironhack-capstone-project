"""YouTube download and metadata layer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
import ssl

from app.core import AppConfig, LOGGER
from app.cache import CacheClient


class AudioDownloader:
    """Downloads audio from YouTube and fetches video metadata."""

    _cache: CacheClient | None = None
    _tracer: Any = None
    _thread_id: str | None = None

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.audio_dir.mkdir(parents=True, exist_ok=True)
        if AudioDownloader._cache is None:
            AudioDownloader._cache = CacheClient(config, use_shared=True)
        if AudioDownloader._tracer is None:
            try:
                from app.core import LangSmithTracer

                AudioDownloader._tracer = LangSmithTracer(config)
            except Exception:
                pass

    def set_thread_id(self, thread_id: str) -> None:
        AudioDownloader._thread_id = thread_id

    def tracer(self) -> Any:
        return AudioDownloader._tracer

    def download(self, youtube_url: str) -> Path:
        yt = self._get_youtube_object(youtube_url)
        audio_stream = yt.streams.filter(only_audio=True).order_by("abr").desc().first()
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
        cache = AudioDownloader._cache
        tracer = self.tracer()
        thread_id = AudioDownloader._thread_id
        clean_url = self._strip_playlist_from_url(youtube_url)
        if cache is not None:
            cached_value = cache.get(f"metadata:{clean_url}")
            if cached_value is not None:
                LOGGER.debug(f"Cache hit for metadata: {clean_url}")
                if tracer:
                    tracer.trace(
                        name="get_video_metadata",
                        inputs={"youtube_url": clean_url},
                        outputs=cached_value,
                        run_type="tool",
                        thread_id=thread_id,
                    )
                return cached_value

        try:
            yt = self._get_youtube_object(clean_url)
            publish_date = getattr(yt, "publish_date", None)
            result = {
                "video_id": self._extract_video_id(clean_url),
                "title": str(getattr(yt, "title", "") or ""),
                "description": str(getattr(yt, "description", "") or ""),
                "author": str(getattr(yt, "author", "") or ""),
                "length_seconds": int(getattr(yt, "length", 0) or 0),
                "views": int(getattr(yt, "views", 0) or 0),
                "publish_date": publish_date.isoformat() if publish_date else "",
                "keywords": list(getattr(yt, "keywords", []) or []),
                "youtube_url": clean_url,
            }
        except Exception as exc:
            LOGGER.warning(f"pytubefix failed, falling back to oembed: {exc}")
            result = self._get_metadata_oembed(clean_url)

        if cache is not None:
            cache.set(f"metadata:{clean_url}", result, ttl=86400)

        if tracer:
            tracer.trace(
                name="get_video_metadata",
                inputs={"youtube_url": clean_url},
                outputs=result,
                run_type="tool",
                thread_id=thread_id,
            )
        return result

    def _get_metadata_oembed(self, youtube_url: str) -> dict[str, Any]:
        video_id = self._extract_video_id(youtube_url)
        oembed_url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = Request(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(req, context=ctx, timeout=10) as response:
            data = json.loads(response.read().decode())
        return {
            "video_id": video_id,
            "title": data.get("title", ""),
            "description": "",
            "author": data.get("author_name", ""),
            "length_seconds": 0,
            "views": 0,
            "publish_date": "",
            "keywords": [],
            "youtube_url": youtube_url,
        }

    def get_video_id(self, youtube_url: str) -> str:
        cache = AudioDownloader._cache
        tracer = self.tracer()
        thread_id = AudioDownloader._thread_id
        clean_url = self._strip_playlist_from_url(youtube_url)
        if cache is not None:
            cached_value = cache.get(f"videoid:{clean_url}")
            if cached_value is not None:
                if tracer:
                    tracer.trace(
                        name="get_video_id",
                        inputs={"youtube_url": clean_url},
                        outputs={"video_id": cached_value},
                        run_type="tool",
                        thread_id=thread_id,
                    )
                return cached_value

        if not self._is_valid_youtube_url(clean_url):
            raise ValueError(
                "Invalid YouTube URL. Please provide a valid youtube.com or youtu.be link."
            )
        video_id = self._extract_video_id(clean_url)

        if cache is not None:
            cache.set(f"videoid:{clean_url}", video_id, ttl=86400)

        if tracer:
            tracer.trace(
                name="get_video_id",
                inputs={"youtube_url": clean_url},
                outputs={"video_id": video_id},
                run_type="tool",
                thread_id=thread_id,
            )
        return video_id

    def find_downloaded_audio(self, video_id: str) -> Path | None:
        tracer = self.tracer()
        thread_id = AudioDownloader._thread_id
        candidates = sorted(self.config.audio_dir.glob(f"{video_id}.*"))
        for candidate in candidates:
            if candidate.is_file() and "_cleaned" not in candidate.stem:
                if tracer:
                    tracer.trace(
                        name="find_downloaded_audio",
                        inputs={"video_id": video_id},
                        outputs={"audio_path": str(candidate)},
                        run_type="tool",
                        thread_id=thread_id,
                    )
                return candidate
        if tracer:
            tracer.trace(
                name="find_downloaded_audio",
                inputs={"video_id": video_id},
                outputs={"audio_path": None},
                run_type="tool",
                thread_id=thread_id,
            )
        return None

    def is_video_processed(self, video_id: str) -> dict[str, Any]:
        cache = AudioDownloader._cache
        tracer = self.tracer()
        thread_id = AudioDownloader._thread_id
        if cache is None:
            return {"processed": False, "reason": "cache_not_available"}

        cached_value = cache.get(f"processed:{video_id}")
        if cached_value is not None:
            if tracer:
                tracer.trace(
                    name="is_video_processed",
                    inputs={"video_id": video_id},
                    outputs=cached_value,
                    run_type="tool",
                    thread_id=thread_id,
                )
            return cached_value

        audio_exists = self.find_downloaded_audio(video_id) is not None
        result = {
            "processed": audio_exists,
            "reason": "audio_exists" if audio_exists else "not_found",
        }
        cache.set(f"processed:{video_id}", result, ttl=86400)
        if tracer:
            tracer.trace(
                name="is_video_processed",
                inputs={"video_id": video_id},
                outputs=result,
                run_type="tool",
                thread_id=thread_id,
            )
        return result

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

        clean_url = self._strip_playlist_from_url(youtube_url)
        if not self._is_valid_youtube_url(clean_url):
            raise ValueError(
                "Invalid YouTube URL. Please provide a valid youtube.com or youtu.be link."
            )

        return YouTube(clean_url)

    def _strip_playlist_from_url(self, url: str) -> str:
        """Remove playlist parameters from YouTube URL."""
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)
        query_params.pop("list", None)
        query_params.pop("index", None)
        new_query = "&".join(f"{k}={v[0]}" for k, v in query_params.items())
        if new_query:
            return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{new_query}"
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
