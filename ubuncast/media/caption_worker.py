"""Isolated, optional Whisper inference. This module never opens audio devices."""

from __future__ import annotations

import queue
import os
from pathlib import Path

from ..config import local_caption_settings, validate_local_caption
from ..whisper_api import WHISPER_DEFAULTS, WhisperAPI


def create_model(settings, cache_directory):
    connection = settings.get("whisper", WHISPER_DEFAULTS)
    if connection["backend"] == "server":
        return WhisperAPI(connection)
    settings = local_caption_settings(settings, connection)
    validate_local_caption(settings)
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if not settings["allow_download"]:
        os.environ["HF_HUB_OFFLINE"] = "1"
    if settings["model_path"] and not all((Path(settings["model_path"]) / name).is_file()
                                            for name in ("model.bin", "config.json", "tokenizer.json")):
        raise ValueError("Choose a converted Whisper model folder containing model.bin, config.json and tokenizer.json, or clear the local folder field.")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Whisper is not installed. Run ./install.sh --captions (or pip install '.[captions]' in the UbunCast environment), then hide and show this source to retry.") from exc
    return WhisperModel(
        settings["model_path"] or settings["model"], device=settings["device"],
        compute_type="int8" if settings["device"] == "cpu" else "float16",
        cpu_threads=settings["cpu_threads"], num_workers=1,
        download_root=cache_directory, local_files_only=not settings["allow_download"],
    )


def recognize(model, audio, settings):
    """Consume the lazy generator here, away from the mixer and Qt."""
    segments, info = model.transcribe(
        audio, language=None if settings["language"] == "auto" else settings["language"],
        task="translate" if settings["translate"] else "transcribe", beam_size=1,
        temperature=0.0, condition_on_previous_text=False, word_timestamps=True,
        vad_filter=True, vad_parameters={"min_silence_duration_ms": 300},
    )
    words = []
    for segment in segments:
        if segment.no_speech_prob > 0.6 or segment.avg_logprob < -1.0:
            continue
        for word in segment.words or []:
            words.append((float(word.start), float(word.end), word.word))
            if len(words) >= 500:
                break
        if len(words) >= 500:
            break
        if not segment.words and getattr(segment, "text", "").strip():
            words.append((float(segment.start), float(segment.end), segment.text))
    return words, info.language


def run(settings, cache_directory, requests, results):
    try:
        model = create_model(settings, cache_directory)
        results.put(("ready", None), timeout=2)
        while True:
            job = requests.get()
            if job is None:
                return
            sequence, start, audio = job
            words, language = recognize(model, audio, settings)
            results.put(("result", (sequence, start, len(audio) / 16000, words, language)), timeout=2)
    except Exception as exc:
        try:
            results.put(("error", str(exc)[:1500]), timeout=1)
        except queue.Full:
            pass
