"""
Video to Audio (MP3 / WAV / FLAC) Conversion Engine for DOCstudioPro.
Extracts audio tracks from video files (MP4, MOV, MKV, AVI, WEBM, etc.) and encodes
MP3, uncompressed WAV, or lossless FLAC audio locally using FFmpeg (system binary or
bundled imageio-ffmpeg).
"""

import math
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple

SUPPORTED_VIDEO_EXTENSIONS: List[str] = [
    "mp4",
    "mov",
    "mkv",
    "avi",
    "webm",
    "flv",
    "wmv",
    "m4v",
    "3gp",
    "mpeg",
    "mpg",
    "ts",
    "ogv",
]

BITRATE_OPTIONS: List[int] = [64, 96, 128, 192, 256, 320]
SAMPLE_RATE_OPTIONS: List[int] = [22050, 44100, 48000]
VALID_SAMPLE_RATES = {8000, 11025, 16000, 22050, 44100, 48000}
OUTPUT_FORMAT_META: Dict[str, Dict[str, str]] = {
    "mp3": {
        "label": "MP3",
        "ext": "mp3",
        "mime_type": "audio/mpeg",
        "description": "Compressed, universal compatibility",
    },
    "wav": {
        "label": "WAV",
        "ext": "wav",
        "mime_type": "audio/wav",
        "description": "Uncompressed lossless PCM audio",
    },
    "flac": {
        "label": "FLAC",
        "ext": "flac",
        "mime_type": "audio/flac",
        "description": "Lossless compressed audio",
    },
}
SUPPORTED_OUTPUT_FORMATS: List[str] = list(OUTPUT_FORMAT_META.keys())
WAV_BIT_DEPTH_OPTIONS: List[int] = [16, 24]


def get_ffmpeg_executable() -> Optional[str]:
    """Return path to system FFmpeg or bundled imageio-ffmpeg executable."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    try:
        import imageio_ffmpeg  # type: ignore

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.isfile(bundled):
            return bundled
    except Exception:
        return None

    return None


def check_ffmpeg_availability() -> Tuple[bool, str]:
    """Check whether FFmpeg is usable and describe where it comes from."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return True, f"FFmpeg ready (system: {os.path.basename(system_ffmpeg)})"

    try:
        import imageio_ffmpeg  # type: ignore

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.isfile(bundled):
            return True, "FFmpeg ready (bundled imageio-ffmpeg)"
    except ImportError:
        return False, "FFmpeg not found. Install imageio-ffmpeg (`pip install imageio-ffmpeg`) or system FFmpeg."
    except Exception as exc:
        return False, f"FFmpeg check failed: {exc}"

    return False, "FFmpeg binary could not be located."


FFMPEG_AVAILABLE: bool = get_ffmpeg_executable() is not None


def _subprocess_creationflags() -> int:
    """Prevent console window flashes on Windows when invoking FFmpeg."""
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def sanitize_audio_filename(
    name: str,
    target_ext: str = "mp3",
    default_name: str = "extracted_audio",
) -> str:
    """Clean an output filename, strip audio/video extensions, and ensure the target extension."""
    clean_ext = target_ext.lstrip(".").lower()
    if clean_ext not in OUTPUT_FORMAT_META:
        raise ValueError(f"Unsupported output format: {target_ext}")
    known_exts = list(dict.fromkeys(SUPPORTED_OUTPUT_FORMATS + SUPPORTED_VIDEO_EXTENSIONS))
    ext_pattern = r"\.(" + "|".join(known_exts) + r")$"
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


def sanitize_mp3_filename(name: str, default_name: str = "extracted_audio") -> str:
    """Clean an output filename, strip video/audio extensions, and ensure `.mp3`."""
    return sanitize_audio_filename(name, target_ext="mp3", default_name=default_name)


def format_timestamp(seconds: Optional[float]) -> str:
    """Format seconds into `MM:SS` or `HH:MM:SS`."""
    if seconds is None or not math.isfinite(seconds) or seconds < 0:
        return "00:00"
    total_sec = int(round(seconds))
    hours, remainder = divmod(total_sec, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def parse_timestamp(value: str) -> float:
    """Parse `SS`, `MM:SS`, or `HH:MM:SS` (with optional decimals) into seconds."""
    text = (value or "").strip()
    if not text:
        raise ValueError("Timestamp cannot be empty.")

    parts = text.split(":")
    if len(parts) > 3:
        raise ValueError(f"Invalid timestamp '{value}'. Use SS, MM:SS, or HH:MM:SS.")

    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(f"Invalid timestamp '{value}'. Use numbers like 45, 01:30, or 01:02:15.") from exc

    if any(not math.isfinite(n) or n < 0 for n in nums):
        raise ValueError(f"Timestamp '{value}' must be a non-negative time value.")

    if len(nums) == 1:
        return nums[0]
    if len(nums) == 2:
        if nums[1] >= 60:
            raise ValueError(f"Seconds must be less than 60 in '{value}'.")
        return nums[0] * 60 + nums[1]
    if nums[1] >= 60 or nums[2] >= 60:
        raise ValueError(f"Minutes and seconds must be less than 60 in '{value}'.")
    return nums[0] * 3600 + nums[1] * 60 + nums[2]


def _parse_ffmpeg_probe_output(stderr_text: str) -> Dict[str, Any]:
    """Extract media metadata fields from `ffmpeg -i` stderr output."""
    info: Dict[str, Any] = {
        "duration_seconds": None,
        "bitrate_kbps": None,
        "has_audio": False,
        "audio_codec": None,
        "audio_sample_rate": None,
        "audio_channels": None,
        "video_codec": None,
        "resolution": None,
    }

    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr_text)
    if dur_match:
        h, m, s = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
        info["duration_seconds"] = round(h * 3600 + m * 60 + s, 3)

    br_match = re.search(r"bitrate:\s*(\d+)\s*kb/s", stderr_text)
    if br_match:
        info["bitrate_kbps"] = int(br_match.group(1))

    video_match = re.search(r"Stream #\d+:\d+[^:]*:\s*Video:\s*([^\r\n]+)", stderr_text)
    if video_match:
        v_line = video_match.group(1)
        info["video_codec"] = v_line.split(",")[0].strip().split(" ")[0]
        res_match = re.search(r"\b(\d{2,5}x\d{2,5})\b", v_line)
        if res_match:
            info["resolution"] = res_match.group(1)

    audio_match = re.search(r"Stream #\d+:\d+[^:]*:\s*Audio:\s*([^\r\n]+)", stderr_text)
    if audio_match:
        a_line = audio_match.group(1)
        info["has_audio"] = True
        info["audio_codec"] = a_line.split(",")[0].strip().split(" ")[0]

        sr_match = re.search(r"(\d+)\s*Hz", a_line)
        if sr_match:
            info["audio_sample_rate"] = int(sr_match.group(1))

        ch_parts = [part.strip() for part in a_line.split(",")]
        if len(ch_parts) >= 3:
            info["audio_channels"] = ch_parts[2]

    return info


def probe_video_info(video_path: str) -> Dict[str, Any]:
    """Inspect duration, video stream, and audio stream properties via FFmpeg."""
    ffmpeg_exe = get_ffmpeg_executable()
    if not ffmpeg_exe:
        raise RuntimeError(
            "FFmpeg is not available. Install `imageio-ffmpeg` (`pip install imageio-ffmpeg`) or system FFmpeg."
        )
    if not os.path.isfile(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")

    cmd = [ffmpeg_exe, "-hide_banner", "-i", video_path]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        creationflags=_subprocess_creationflags(),
    )
    info = _parse_ffmpeg_probe_output(result.stderr or "")
    info["file_size_bytes"] = os.path.getsize(video_path)
    return info


def probe_video_bytes(video_bytes: bytes, filename: str = "input.mp4") -> Dict[str, Any]:
    """Inspect media properties from raw uploaded video bytes."""
    if not video_bytes:
        raise ValueError("Uploaded video file is empty.")

    ext = os.path.splitext(filename)[1].lower() or ".mp4"
    with tempfile.TemporaryDirectory(prefix="docstudio_probe_") as tmp_dir:
        tmp_path = os.path.join(tmp_dir, f"input{ext}")
        with open(tmp_path, "wb") as f:
            f.write(video_bytes)
        return probe_video_info(tmp_path)


def convert_video_to_audio(
    video_bytes: Optional[bytes] = None,
    video_path: Optional[str] = None,
    filename: str = "video.mp4",
    output_format: str = "mp3",
    output_filename: Optional[str] = None,
    bitrate_kbps: int = 192,
    sample_rate: Optional[int] = 44100,
    channels: Optional[int] = 2,
    wav_bit_depth: int = 16,
    flac_compression_level: int = 5,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    normalize_volume: bool = False,
    id3_title: Optional[str] = None,
    id3_artist: Optional[str] = None,
    id3_album: Optional[str] = None,
    timeout_seconds: int = 600,
) -> Dict[str, Any]:
    """
    Extract audio from a video file and encode it as MP3, WAV, or FLAC.
    Exactly one of `video_bytes` or `video_path` must be supplied.
    """
    ffmpeg_exe = get_ffmpeg_executable()
    if not ffmpeg_exe:
        raise RuntimeError(
            "FFmpeg is not available. Install `imageio-ffmpeg` (`pip install imageio-ffmpeg`) or system FFmpeg."
        )

    fmt = (output_format or "mp3").strip().lower().lstrip(".")
    if fmt not in OUTPUT_FORMAT_META:
        raise ValueError(f"Unsupported output format '{output_format}'. Choose from: {', '.join(SUPPORTED_OUTPUT_FORMATS)}.")

    fmt_meta = OUTPUT_FORMAT_META[fmt]

    if (video_bytes is None) == (video_path is None):
        raise ValueError("Provide exactly one of video_bytes or video_path.")

    if fmt == "mp3" and not (32 <= int(bitrate_kbps) <= 320):
        raise ValueError("Bitrate must be between 32 and 320 kbps.")

    if fmt == "wav" and int(wav_bit_depth) not in WAV_BIT_DEPTH_OPTIONS:
        raise ValueError("WAV bit depth must be 16 or 24.")

    if fmt == "flac" and not (0 <= int(flac_compression_level) <= 12):
        raise ValueError("FLAC compression level must be between 0 and 12.")

    if sample_rate is not None and int(sample_rate) not in VALID_SAMPLE_RATES:
        raise ValueError(f"Unsupported sample rate: {sample_rate} Hz.")

    if channels is not None and int(channels) not in (1, 2):
        raise ValueError("Channels must be 1 (Mono), 2 (Stereo), or None (Original).")

    if start_time is not None and (not math.isfinite(start_time) or start_time < 0):
        raise ValueError("Start time must be a non-negative number of seconds.")

    if end_time is not None and (not math.isfinite(end_time) or end_time <= 0):
        raise ValueError("End time must be greater than 0 seconds.")

    if start_time is not None and end_time is not None and end_time <= start_time:
        raise ValueError("End time must be greater than start time.")

    default_base = os.path.splitext(os.path.basename(filename or "extracted_audio"))[0] or "extracted_audio"
    final_name = sanitize_audio_filename(
        output_filename or default_base,
        target_ext=fmt_meta["ext"],
        default_name=default_base,
    )
    ext = os.path.splitext(filename or "")[1].lower() or ".mp4"

    with tempfile.TemporaryDirectory(prefix=f"docstudio_vid2{fmt}_") as tmp_dir:
        if video_bytes is not None:
            if not video_bytes:
                raise ValueError("Uploaded video file is empty.")
            input_path = os.path.join(tmp_dir, f"input{ext}")
            with open(input_path, "wb") as f:
                f.write(video_bytes)
            input_size = len(video_bytes)
        else:
            assert video_path is not None
            if not os.path.isfile(video_path):
                raise FileNotFoundError(f"Video file not found: {video_path}")
            input_path = video_path
            input_size = os.path.getsize(video_path)
            if input_size == 0:
                raise ValueError("Input video file is empty.")

        media_info = probe_video_info(input_path)
        if not media_info["has_audio"]:
            raise ValueError("This video file does not contain an audio track to extract.")

        src_duration = media_info.get("duration_seconds")
        if start_time is not None and src_duration is not None and start_time >= src_duration:
            raise ValueError(
                f"Start time ({format_timestamp(start_time)}) is past the video duration "
                f"({format_timestamp(src_duration)})."
            )

        output_path = os.path.join(tmp_dir, f"output.{fmt_meta['ext']}")
        cmd: List[str] = [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error"]

        if start_time is not None and start_time > 0:
            cmd.extend(["-ss", f"{start_time:.3f}"])

        cmd.extend(["-i", input_path])

        if end_time is not None:
            clip_duration = end_time - (start_time or 0.0)
            cmd.extend(["-t", f"{clip_duration:.3f}"])

        cmd.extend(["-vn", "-map", "0:a:0"])

        if fmt == "mp3":
            cmd.extend(["-acodec", "libmp3lame", "-b:a", f"{int(bitrate_kbps)}k"])
        elif fmt == "wav":
            pcm_codec = "pcm_s24le" if int(wav_bit_depth) == 24 else "pcm_s16le"
            cmd.extend(["-acodec", pcm_codec])
        elif fmt == "flac":
            cmd.extend([
                "-acodec", "flac",
                "-compression_level", str(int(flac_compression_level)),
                "-frame_size", "4096",
            ])

        effective_sr = int(sample_rate) if sample_rate is not None else (
            media_info.get("audio_sample_rate") if normalize_volume else None
        )
        if effective_sr is not None:
            cmd.extend(["-ar", str(int(effective_sr))])

        if channels is not None:
            cmd.extend(["-ac", str(int(channels))])

        if normalize_volume:
            if fmt == "flac":
                cmd.extend(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11,asetnsamples=n=4096:p=0"])
            else:
                cmd.extend(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"])

        metadata_pairs = [
            ("title", id3_title),
            ("artist", id3_artist),
            ("album", id3_album),
        ]
        for key, value in metadata_pairs:
            if value and value.strip():
                cmd.extend(["-metadata", f"{key}={value.strip()}"])

        if fmt == "mp3":
            cmd.extend(["-id3v2_version", "3"])

        cmd.append(output_path)

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            creationflags=_subprocess_creationflags(),
        )
        if proc.returncode != 0 or not os.path.isfile(output_path):
            detail = (proc.stderr or "").strip() or "FFmpeg returned an unexpected error."
            raise RuntimeError(f"Audio extraction failed: {detail}")

        with open(output_path, "rb") as f:
            audio_bytes = f.read()

        if not audio_bytes:
            raise RuntimeError(f"Audio extraction produced an empty {fmt_meta['label']} file.")

        out_info = probe_video_info(output_path)
        out_size = len(audio_bytes)
        reduction_pct = round((1.0 - (out_size / input_size)) * 100.0, 1) if input_size > 0 else 0.0

        quality_summary = (
            f"{int(bitrate_kbps)} kbps"
            if fmt == "mp3"
            else (
                f"{int(wav_bit_depth)}-bit PCM"
                if fmt == "wav"
                else f"Lossless (level {int(flac_compression_level)})"
            )
        )

        return {
            "audio_bytes": audio_bytes,
            "output_filename": final_name,
            "format": fmt,
            "format_label": fmt_meta["label"],
            "mime_type": fmt_meta["mime_type"],
            "size_bytes": out_size,
            "input_size_bytes": input_size,
            "reduction_percent": reduction_pct,
            "duration_seconds": out_info.get("duration_seconds"),
            "bitrate_kbps": int(bitrate_kbps) if fmt == "mp3" else out_info.get("bitrate_kbps"),
            "quality_summary": quality_summary,
            "sample_rate": int(sample_rate) if sample_rate is not None else out_info.get("audio_sample_rate"),
            "channels": int(channels) if channels is not None else None,
            "source_info": media_info,
        }


def convert_video_to_mp3(
    video_bytes: Optional[bytes] = None,
    video_path: Optional[str] = None,
    filename: str = "video.mp4",
    output_filename: Optional[str] = None,
    bitrate_kbps: int = 192,
    sample_rate: Optional[int] = 44100,
    channels: Optional[int] = 2,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    normalize_volume: bool = False,
    id3_title: Optional[str] = None,
    id3_artist: Optional[str] = None,
    id3_album: Optional[str] = None,
    timeout_seconds: int = 600,
) -> Dict[str, Any]:
    """Backward-compatible wrapper that extracts MP3 audio from a video file."""
    return convert_video_to_audio(
        video_bytes=video_bytes,
        video_path=video_path,
        filename=filename,
        output_format="mp3",
        output_filename=output_filename,
        bitrate_kbps=bitrate_kbps,
        sample_rate=sample_rate,
        channels=channels,
        start_time=start_time,
        end_time=end_time,
        normalize_volume=normalize_volume,
        id3_title=id3_title,
        id3_artist=id3_artist,
        id3_album=id3_album,
        timeout_seconds=timeout_seconds,
    )
