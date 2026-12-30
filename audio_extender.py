"""
Audio Length Extender Engine for DOCstudioPro.
Appends silent (blank) audio at the end of a song or audio clip to reach a target
total duration or add an exact amount of silence, locally via FFmpeg.
"""

import math
import os
import re
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

from video_to_audio import (
    _subprocess_creationflags,
    check_ffmpeg_availability,
    format_timestamp,
    get_ffmpeg_executable,
    parse_timestamp,
    probe_video_bytes,
    probe_video_info,
)

SUPPORTED_AUDIO_INPUT_EXTENSIONS: List[str] = [
    "mp3",
    "wav",
    "flac",
    "m4a",
    "aac",
    "ogg",
    "opus",
    "wma",
]

AUDIO_OUTPUT_META: Dict[str, Dict[str, str]] = {
    "mp3": {"label": "MP3", "ext": "mp3", "mime": "audio/mpeg"},
    "wav": {"label": "WAV", "ext": "wav", "mime": "audio/wav"},
    "flac": {"label": "FLAC", "ext": "flac", "mime": "audio/flac"},
    "m4a": {"label": "M4A", "ext": "m4a", "mime": "audio/mp4"},
    "ogg": {"label": "OGG", "ext": "ogg", "mime": "audio/ogg"},
}

MAX_EXTRA_SECONDS = 3600.0 * 4  # 4 hours safety cap
MAX_TOTAL_SECONDS = 3600.0 * 6  # 6 hours safety cap


def normalize_audio_format(fmt_or_ext: Optional[str]) -> str:
    """Normalize an extension or format label to a supported output key."""
    token = (fmt_or_ext or "mp3").strip().lower().lstrip(".")
    if token == "mpeg":
        return "mp3"
    if token == "aac":
        return "m4a"
    if token in AUDIO_OUTPUT_META:
        return token
    return "mp3"


def sanitize_extended_filename(
    name: str,
    target_ext: str,
    default_name: str = "extended_audio",
) -> str:
    """Clean an output audio filename and enforce target extension."""
    clean_ext = target_ext.lstrip(".").lower()
    ext_pattern = r"\.(" + "|".join(SUPPORTED_AUDIO_INPUT_EXTENSIONS) + r")$"
    if not name or not name.strip():
        base = default_name
    else:
        base = name.strip()
        base = re.sub(ext_pattern, "", base, flags=re.IGNORECASE)
        base = re.sub(r'[\\/*?:"<>|]', "_", base)
        base = base.strip(". ")
        if not base:
            base = default_name
    return f"{base}.{clean_ext}"


def probe_audio_bytes(audio_bytes: bytes, filename: str = "song.mp3") -> Dict[str, Any]:
    """Inspect duration, codec, sample rate, channels, and bitrate of uploaded audio."""
    return probe_video_bytes(audio_bytes, filename=filename)


def extend_audio_with_silence(
    audio_bytes: bytes,
    filename: str = "song.mp3",
    extra_seconds: Optional[float] = None,
    target_total_seconds: Optional[float] = None,
    output_format: Optional[str] = None,
    output_filename: Optional[str] = None,
    bitrate_kbps: int = 192,
    wav_bit_depth: int = 16,
    flac_compression_level: int = 5,
    fade_out_seconds: float = 0.0,
    timeout_seconds: int = 600,
) -> Dict[str, Any]:
    """
    Append blank silence to the end of an audio track.
    Supply exactly one of `extra_seconds` or `target_total_seconds`.
    """
    ffmpeg_exe = get_ffmpeg_executable()
    if not ffmpeg_exe:
        raise RuntimeError(
            "FFmpeg is not available. Install `imageio-ffmpeg` (`pip install imageio-ffmpeg`) or system FFmpeg."
        )

    if not audio_bytes:
        raise ValueError("Uploaded audio file is empty.")

    if (extra_seconds is None) == (target_total_seconds is None):
        raise ValueError("Provide exactly one of extra_seconds or target_total_seconds.")

    src_ext = os.path.splitext(filename or "")[1].lower().lstrip(".") or "mp3"
    fmt = normalize_audio_format(output_format if output_format else src_ext)
    fmt_meta = AUDIO_OUTPUT_META[fmt]

    if fmt in ("mp3", "m4a", "ogg") and not (32 <= int(bitrate_kbps) <= 320):
        raise ValueError("Bitrate must be between 32 and 320 kbps.")
    if fmt == "wav" and int(wav_bit_depth) not in (16, 24):
        raise ValueError("WAV bit depth must be 16 or 24.")
    if fmt == "flac" and not (0 <= int(flac_compression_level) <= 12):
        raise ValueError("FLAC compression level must be between 0 and 12.")
    if not math.isfinite(fade_out_seconds) or fade_out_seconds < 0:
        raise ValueError("Fade-out duration must be non-negative.")

    base_name = os.path.splitext(os.path.basename(filename or "song"))[0] or "song"
    final_name = sanitize_extended_filename(
        output_filename or f"{base_name}_extended",
        target_ext=fmt_meta["ext"],
        default_name=f"{base_name}_extended",
    )

    with tempfile.TemporaryDirectory(prefix="docstudio_audiopad_") as tmp_dir:
        in_path = os.path.join(tmp_dir, f"input.{src_ext}")
        out_path = os.path.join(tmp_dir, f"output.{fmt_meta['ext']}")
        with open(in_path, "wb") as f:
            f.write(audio_bytes)

        src_info = probe_video_info(in_path)
        if not src_info.get("has_audio"):
            raise ValueError("No audio stream was found in the uploaded file.")

        src_dur = src_info.get("duration_seconds")
        if src_dur is None or src_dur <= 0:
            raise ValueError("Could not determine the duration of the uploaded audio file.")

        if extra_seconds is not None:
            if not math.isfinite(extra_seconds) or extra_seconds <= 0:
                raise ValueError("Silence duration to add must be greater than 0 seconds.")
            added_sec = float(extra_seconds)
            final_dur = src_dur + added_sec
        else:
            assert target_total_seconds is not None
            if not math.isfinite(target_total_seconds) or target_total_seconds <= src_dur:
                raise ValueError(
                    f"Target length ({format_timestamp(target_total_seconds)}) must be longer than "
                    f"the original song length ({format_timestamp(src_dur)})."
                )
            final_dur = float(target_total_seconds)
            added_sec = final_dur - src_dur

        if added_sec > MAX_EXTRA_SECONDS:
            raise ValueError(f"Cannot add more than {format_timestamp(MAX_EXTRA_SECONDS)} of silence at once.")
        if final_dur > MAX_TOTAL_SECONDS:
            raise ValueError(f"Resulting audio length cannot exceed {format_timestamp(MAX_TOTAL_SECONDS)}.")

        filters: List[str] = []
        effective_fade = min(float(fade_out_seconds), src_dur)
        if effective_fade > 0:
            fade_start = max(0.0, src_dur - effective_fade)
            filters.append(f"afade=t=out:st={fade_start:.3f}:d={effective_fade:.3f}")

        filters.append(f"apad=whole_dur={final_dur:.3f}")
        if fmt == "flac":
            filters.append("asetnsamples=n=4096:p=0")

        cmd: List[str] = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-i", in_path,
            "-vn",
            "-map", "0:a:0",
            "-af", ",".join(filters),
            "-t", f"{final_dur:.3f}",
        ]

        if src_info.get("audio_sample_rate"):
            cmd.extend(["-ar", str(int(src_info["audio_sample_rate"]))])

        if fmt == "mp3":
            cmd.extend(["-acodec", "libmp3lame", "-b:a", f"{int(bitrate_kbps)}k", "-id3v2_version", "3"])
        elif fmt == "wav":
            cmd.extend(["-acodec", "pcm_s24le" if int(wav_bit_depth) == 24 else "pcm_s16le"])
        elif fmt == "flac":
            cmd.extend([
                "-acodec", "flac",
                "-compression_level", str(int(flac_compression_level)),
                "-frame_size", "4096",
            ])
        elif fmt == "m4a":
            cmd.extend(["-acodec", "aac", "-b:a", f"{int(bitrate_kbps)}k"])
        elif fmt == "ogg":
            cmd.extend(["-acodec", "libvorbis", "-b:a", f"{int(bitrate_kbps)}k"])

        cmd.append(out_path)

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            creationflags=_subprocess_creationflags(),
        )
        if proc.returncode != 0 or not os.path.isfile(out_path):
            detail = (proc.stderr or "").strip() or "FFmpeg returned an unexpected error."
            raise RuntimeError(f"Audio extension failed: {detail}")

        with open(out_path, "rb") as f:
            out_bytes = f.read()

        if not out_bytes:
            raise RuntimeError("Audio extension produced an empty file.")

        out_info = probe_video_info(out_path)
        return {
            "audio_bytes": out_bytes,
            "output_filename": final_name,
            "format": fmt,
            "format_label": fmt_meta["label"],
            "mime_type": fmt_meta["mime"],
            "size_bytes": len(out_bytes),
            "orig_size_bytes": len(audio_bytes),
            "orig_duration_seconds": src_dur,
            "added_silence_seconds": round(added_sec, 3),
            "duration_seconds": out_info.get("duration_seconds") or final_dur,
            "sample_rate": out_info.get("audio_sample_rate") or src_info.get("audio_sample_rate"),
            "fade_out_seconds": effective_fade,
        }


__all__ = [
    "AUDIO_OUTPUT_META",
    "SUPPORTED_AUDIO_INPUT_EXTENSIONS",
    "check_ffmpeg_availability",
    "extend_audio_with_silence",
    "format_timestamp",
    "normalize_audio_format",
    "parse_timestamp",
    "probe_audio_bytes",
    "sanitize_extended_filename",
]
