"""Audio cleanup and transcription layer."""

from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from app.core import AppConfig, LOGGER, build_openai_client, preprocess_text


class AudioProcessor:
    """Processes audio and prepares transcript chunks with metadata."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.config.transcripts_dir.mkdir(parents=True, exist_ok=True)

    def clean_audio(self, audio_path: Path) -> Path:
        try:
            from pydub import AudioSegment
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency 'pydub'. Install it with: pip install pydub") from exc

        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        try:
            segment = AudioSegment.from_file(audio_path)
            cleaned = segment.set_frame_rate(self.config.cleaned_audio_sample_rate).set_channels(1)
            output_path = audio_path.with_name(f"{audio_path.stem}_cleaned.wav")
            cleaned.export(output_path, format="wav")
            return output_path
        except Exception as exc:
            raise RuntimeError(
                "Audio cleanup failed. Ensure ffmpeg is installed and accessible to pydub."
            ) from exc

    def transcribe_audio_file(self, audio_path: Path) -> list[dict[str, Any]]:
        # For local ASR models, prefer Transformers' built-in long-form ASR chunking
        # (`chunk_length_s` in the pipeline) over external pre-splitting.
        if not self.config.use_openai_transcription:
            return self._transcribe_audio_local(audio_path)

        # Keep existing OpenAI strategy: split audio and transcribe chunks in parallel.
        chunk_jobs = self._split_audio_for_transcription(audio_path)
        if not chunk_jobs:
            return []

        merged_words: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=self._resolve_transcription_workers(len(chunk_jobs))) as executor:
            futures = {
                executor.submit(self._transcribe_chunk_with_offset, chunk_path, start_s): (chunk_path, start_s)
                for chunk_path, start_s in chunk_jobs
            }
            for future in as_completed(futures):
                chunk_path, _start_s = futures[future]
                try:
                    merged_words.extend(future.result())
                except Exception as exc:
                    raise RuntimeError(f"Transcription failed for chunk: {chunk_path}") from exc

        merged_words.sort(key=lambda item: (float(item.get("start", 0.0)), float(item.get("end", 0.0))))
        return self._deduplicate_overlap_words(merged_words)

    def _resolve_transcription_workers(self, chunk_count: int) -> int:
        return max(1, min(int(self.config.transcription_parallel_workers), chunk_count))

    def _transcribe_chunk_with_offset(self, chunk_path: Path, start_offset_s: float) -> list[dict[str, Any]]:
        if self.config.use_openai_transcription:
            chunk_words = self._transcribe_audio_openai(chunk_path)
        else:
            chunk_words = self._transcribe_audio_local(chunk_path)
        adjusted_words: list[dict[str, Any]] = []
        for token in chunk_words:
            word = str(token.get("word", "")).strip()
            if not word:
                continue
            start = float(token.get("start", 0.0)) + start_offset_s
            end = float(token.get("end", start)) + start_offset_s
            adjusted_words.append({"word": word, "start": start, "end": end})
        return adjusted_words

    def _deduplicate_overlap_words(self, words: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not words:
            return []
        deduped: list[dict[str, Any]] = []
        for token in words:
            word = str(token.get("word", "")).strip()
            start = float(token.get("start", 0.0))
            end = float(token.get("end", start))
            if not word:
                continue
            if deduped:
                prev = deduped[-1]
                same_word = str(prev.get("word", "")).strip() == word
                prev_start = float(prev.get("start", 0.0))
                if same_word and abs(start - prev_start) <= 0.25:
                    continue
            deduped.append({"word": word, "start": start, "end": end})
        return deduped

    def _split_audio_for_transcription(self, audio_path: Path) -> list[tuple[Path, float]]:
        try:
            from pydub import AudioSegment
            from pydub.silence import detect_nonsilent
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency 'pydub'. Install it with: pip install pydub") from exc

        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        audio = AudioSegment.from_file(audio_path)
        audio_len_ms = len(audio)
        if audio_len_ms <= 0:
            return []

        silence_threshold = audio.dBFS + float(self.config.transcription_silence_thresh_db_offset)
        nonsilent_ranges = detect_nonsilent(
            audio,
            min_silence_len=int(self.config.transcription_min_silence_len_ms),
            silence_thresh=silence_threshold,
            seek_step=int(self.config.transcription_seek_step_ms),
        )

        # Fallback when silence detection is too aggressive.
        if not nonsilent_ranges:
            nonsilent_ranges = [[0, audio_len_ms]]

        max_chunk_ms = int(self.config.transcription_chunk_max_seconds * 1000)
        overlap_ratio = max(0.0, min(0.5, float(self.config.transcription_overlap_ratio)))

        chunk_ranges: list[tuple[int, int]] = []
        current_start, current_end = int(nonsilent_ranges[0][0]), int(nonsilent_ranges[0][1])
        for start_ms, end_ms in nonsilent_ranges[1:]:
            start_ms = int(start_ms)
            end_ms = int(end_ms)
            projected_end = max(current_end, end_ms)
            if (projected_end - current_start) > max_chunk_ms:
                chunk_ranges.append((current_start, current_end))
                current_start, current_end = start_ms, end_ms
            else:
                current_end = projected_end
        chunk_ranges.append((current_start, current_end))

        overlapped_ranges: list[tuple[int, int]] = []
        for index, (base_start, base_end) in enumerate(chunk_ranges):
            duration_ms = max(1, base_end - base_start)
            overlap_ms = int(math.ceil(duration_ms * overlap_ratio))
            # One-sided overlap: keep current chunk end fixed and only shift
            # the next chunk start earlier to preserve context continuity.
            expanded_start = max(0, base_start - overlap_ms if index > 0 else base_start)
            overlapped_ranges.append((expanded_start, base_end))

        chunk_dir = self.config.transcripts_dir / f"{audio_path.stem}_chunks"
        chunk_dir.mkdir(parents=True, exist_ok=True)

        chunk_jobs: list[tuple[Path, float]] = []
        for idx, (start_ms, end_ms) in enumerate(overlapped_ranges):
            if end_ms <= start_ms:
                continue
            chunk_path = chunk_dir / f"{audio_path.stem}_chunk_{idx:04d}.wav"
            audio[start_ms:end_ms].export(chunk_path, format="wav")
            chunk_jobs.append((chunk_path, start_ms / 1000.0))

        LOGGER.info(
            "Prepared %s transcription chunk(s) from %s (duration=%.2fs).",
            len(chunk_jobs),
            audio_path.name,
            audio_len_ms / 1000.0,
        )
        return chunk_jobs

    def _transcribe_audio_openai(self, audio_path: Path) -> list[dict[str, Any]]:
        client = build_openai_client(self.config)
        try:
            with audio_path.open("rb") as audio_file:
                response = client.audio.transcriptions.create(
                    model=self.config.openai_transcription_model,
                    file=audio_file,
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                )
        except Exception as exc:
            if self.config.fallback_to_local_on_openai_network_error:
                LOGGER.warning(
                    "OpenAI transcription unavailable (%s). Falling back to local transcription.",
                    exc,
                )
                return self._transcribe_audio_local(audio_path)
            raise RuntimeError(
                "OpenAI transcription failed due to network/DNS issue. "
                "Check connectivity to api.openai.com or enable local fallback."
            ) from exc

        segments = getattr(response, "segments", None)
        if segments is None and isinstance(response, dict):
            segments = response.get("segments")
        if segments is None:
            segments = []

        transcript_words: list[dict[str, Any]] = []
        for token in segments:
            word = getattr(token, "text", None) if not isinstance(token, dict) else token.get("text")
            start = getattr(token, "start", None) if not isinstance(token, dict) else token.get("start")
            end = getattr(token, "end", None) if not isinstance(token, dict) else token.get("end")
            if word is None or start is None or end is None:
                continue
            clean_word = str(word).strip()
            if not clean_word:
                continue
            transcript_words.append(
                {"word": clean_word, "start": float(start), "end": float(end)}
            )
        return transcript_words

    def _transcribe_audio_local(self, audio_path: Path) -> list[dict[str, Any]]:
        try:
            import torch
            from transformers import AutoProcessor
            try:
                from transformers import pipeline
            except ImportError:
                from transformers.pipelines import pipeline
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Missing dependencies for transcription. Install with: pip install torch transformers"
            ) from exc
        except ImportError as exc:
            raise RuntimeError(
                "Transformers ASR pipeline import failed. "
                "Please reinstall a full transformers build: pip install -U transformers"
            ) from exc

        device = 0 if torch.cuda.is_available() else -1
        torch_dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        asr = pipeline(
            task="automatic-speech-recognition",
            model=self.config.whisper_model_id,
            chunk_length_s=self.config.asr_chunk_length_s,
            batch_size=self.config.asr_batch_size,
            device=device,
            torch_dtype=torch_dtype,
        )
        generation_kwargs: dict[str, Any] = {"task": "transcribe"}
        forced_decoder_ids = None
        try:
            processor = AutoProcessor.from_pretrained(self.config.whisper_model_id)
            get_decoder_prompt_ids = getattr(processor, "get_decoder_prompt_ids", None)
            if callable(get_decoder_prompt_ids):
                forced_decoder_ids = get_decoder_prompt_ids(
                    language=self.config.whisper_language,
                    task="transcribe",
                )
        except Exception as exc:
            LOGGER.warning(
                "Could not configure Whisper forced_decoder_ids for %s (%s). Continuing without forced ids.",
                self.config.whisper_model_id,
                exc,
            )
        if forced_decoder_ids is not None:
            generation_kwargs["forced_decoder_ids"] = forced_decoder_ids
        elif str(self.config.whisper_model_id).endswith(".en"):
            generation_kwargs["language"] = "english"
        try:
            result = asr(
                str(audio_path),
                return_timestamps="word",
                generate_kwargs=generation_kwargs,
            )
        except RuntimeError as exc:
            message = str(exc).lower()
            whisper_timestamp_bug = (
                "generation_whisper" in message
                or "token_timestamps" in message
                or "size of tensor a" in message
            )
            if not whisper_timestamp_bug:
                raise
            LOGGER.warning(
                "Whisper word-level timestamps failed for %s (%s). "
                "Retrying with segment-level timestamps.",
                audio_path.name,
                exc,
            )
            result = asr(
                str(audio_path),
                return_timestamps=True,
                generate_kwargs=generation_kwargs,
            )

        raw_chunks = result.get("chunks", [])
        transcript_words: list[dict[str, Any]] = []
        for item in raw_chunks:
            timestamp = item.get("timestamp")
            if not isinstance(timestamp, tuple) or len(timestamp) != 2:
                continue
            start, end = timestamp
            if start is None or end is None:
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            transcript_words.append({"word": text, "start": float(start), "end": float(end)})

        return transcript_words

    def chunk_audio(self, transcript_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Chunks transcript into overlapping segment windows for better retrieval quality."""
        if not transcript_words:
            return []

        segments: list[dict[str, Any]] = []
        for token in transcript_words:
            raw_text = str(token.get("word", "")).strip()
            start = float(token.get("start", 0.0))
            end = float(token.get("end", start))
            clean_text = preprocess_text(raw_text)
            if not clean_text:
                continue
            segments.append({"text": clean_text, "start": start, "end": end})

        if not segments:
            return []

        overlap_ratio = max(0.0, min(0.5, float(self.config.transcript_chunk_overlap_ratio)))
        overlap_seconds = self.config.transcript_chunk_max_seconds * overlap_ratio

        chunks: list[dict[str, Any]] = []
        i = 0
        while i < len(segments):
            chunk_start = segments[i]["start"]
            chunk_texts: list[str] = []
            chunk_word_count = 0
            j = i
            chunk_end = chunk_start

            while j < len(segments):
                seg = segments[j]
                seg_text = str(seg["text"])
                seg_end = float(seg["end"])
                seg_words = seg_text.split()
                projected_word_count = chunk_word_count + len(seg_words)
                projected_duration = seg_end - chunk_start

                if chunk_texts and (
                    projected_word_count > self.config.transcript_chunk_max_words
                    or projected_duration > self.config.transcript_chunk_max_seconds
                ):
                    break

                chunk_texts.append(seg_text)
                chunk_word_count = projected_word_count
                chunk_end = seg_end
                j += 1

            if not chunk_texts:
                i += 1
                continue

            chunks.append(
                {
                    "chunk_id": len(chunks),
                    "text": " ".join(chunk_texts).strip(),
                    "start": chunk_start,
                    "end": chunk_end,
                    "word_count": chunk_word_count,
                }
            )

            if j >= len(segments):
                break

            next_start_threshold = max(chunk_start, chunk_end - overlap_seconds)
            next_i = i + 1
            while next_i < j and float(segments[next_i]["start"]) < next_start_threshold:
                next_i += 1
            i = min(next_i, j)

        return chunks
