"""
URL to Audio (MP3 / WAV / FLAC) Engine for DOCstudioPro.
Downloads audio from direct public non-DRM media URLs or public non-DRM pages
supported by yt-dlp (user-owned or permitted content only) and converts locally
with FFmpeg.

Explicitly does NOT support Spotify or other DRM-protected streaming services,
and never attempts login, paywall, CAPTCHA, or anti-bot bypasses.
"""

import ipaddress
import os
import re
import socket
import tempfile
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests

from video_to_audio import (
    BITRATE_OPTIONS,
    OUTPUT_FORMAT_META,
    SAMPLE_RATE_OPTIONS,
    SUPPORTED_VIDEO_EXTENSIONS,
    check_ffmpeg_availability,
    convert_video_to_audio,
    format_timestamp,
    get_ffmpeg_executable,
    probe_video_info,
    sanitize_audio_filename,
)

DIRECT_AUDIO_EXTENSIONS: List[str] = ["mp3", "wav", "flac", "m4a", "aac", "ogg", "opus", "wma"]
DIRECT_MEDIA_EXTENSIONS = set(DIRECT_AUDIO_EXTENSIONS + SUPPORTED_VIDEO_EXTENSIONS)
MAX_DOWNLOAD_BYTES = 250 * 1024 * 1024  # 250 MB safety cap
MAX_REDIRECTS = 5
REQUEST_TIMEOUT_SEC = 30

# DRM-protected commercial music services — explicitly blocked
BLOCKED_DRM_DOMAINS: Dict[str, str] = {
    "spotify.com": "Spotify",
    "spotify.link": "Spotify",
    "spoti.fi": "Spotify",
    "music.apple.com": "Apple Music",
    "tidal.com": "Tidal",
    "deezer.com": "Deezer",
    "pandora.com": "Pandora",
}
BLOCKED_DRM_PREFIXES: Tuple[Tuple[str, str], ...] = (
    ("music.amazon.", "Amazon Music"),
)


def check_ytdlp_availability() -> Tuple[bool, str]:
    """Check whether yt-dlp is installed for public non-DRM page extraction."""
    try:
        import yt_dlp  # type: ignore

        ver = getattr(getattr(yt_dlp, "version", None), "__version__", "installed")
        return True, f"yt-dlp ready ({ver})"
    except ImportError:
        return (
            False,
            "yt-dlp is not installed. Direct media links still work; install yt-dlp (`pip install yt-dlp`) for public page URLs.",
        )


def _match_blocked_drm_service(hostname: str) -> Optional[str]:
    """Return service name if hostname belongs to a blocked DRM-protected music platform."""
    host = (hostname or "").lower().rstrip(".")
    for domain, label in BLOCKED_DRM_DOMAINS.items():
        if host == domain or host.endswith("." + domain):
            return label
    for prefix, label in BLOCKED_DRM_PREFIXES:
        if host.startswith(prefix) or f".{prefix}" in host:
            return label
    return None


def _is_disallowed_ip(ip_str: str) -> bool:
    """Block loopback, private, link-local, multicast, and reserved addresses (SSRF guard)."""
    addr = ipaddress.ip_address(ip_str)
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_media_url(raw_url: str, resolve_dns: bool = True) -> str:
    """
    Validate URL scheme, block DRM music platforms, and block local/private targets.
    Returns cleaned URL string or raises ValueError with a user-facing message.
    """
    url = (raw_url or "").strip()
    if not url:
        raise ValueError("Please enter a URL.")

    lower = url.lower()
    if lower.startswith("spotify:"):
        raise ValueError(
            "Spotify links are not supported because Spotify streams are DRM-protected. "
            "Upload a local file you own or provide a non-DRM public media URL."
        )

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs are supported.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("The URL is missing a valid hostname.")

    blocked = _match_blocked_drm_service(hostname)
    if blocked:
        raise ValueError(
            f"{blocked} links are not supported because {blocked} streams are DRM-protected. "
            "Upload a local file you own or provide a non-DRM public media URL."
        )

    if hostname.lower() in ("localhost", "localhost.localdomain") or hostname.lower().endswith(".local"):
        raise ValueError("Local network URLs are not allowed.")

    if resolve_dns:
        try:
            addr_infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve hostname '{hostname}'. Check the URL and internet connection.") from exc
        for info in addr_infos:
            ip_str = info[4][0]
            try:
                if _is_disallowed_ip(ip_str):
                    raise ValueError("Local or private network URLs are not allowed.")
            except ValueError as exc:
                if "not allowed" in str(exc):
                    raise

    return url


def is_direct_media_url(url: str) -> bool:
    """Return True if the URL path directly ends in a known audio or video extension."""
    path = urlparse(url).path or ""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return ext in DIRECT_MEDIA_EXTENSIONS


def _safe_filename_from_url_or_title(title: Optional[str], url: str, target_ext: str) -> str:
    """Derive a clean output filename from page title or URL path."""
    if title and title.strip():
        candidate = re.sub(r"\s+", " ", title.strip())[:100]
        return sanitize_audio_filename(candidate, target_ext=target_ext, default_name="web_audio")
    path_name = os.path.basename(urlparse(url).path or "")
    base = os.path.splitext(path_name)[0] or "web_audio"
    return sanitize_audio_filename(base, target_ext=target_ext, default_name="web_audio")


def _friendly_extraction_error(err_msg: str) -> str:
    """Translate common yt-dlp failure messages into clear, honest guidance."""
    low = (err_msg or "").lower()
    if "drm" in low or "widevine" in low or "fairplay" in low or "playready" in low:
        return "This media stream is DRM-protected and cannot be downloaded."
    if any(tok in low for tok in ("login", "sign in", "cookies", "private", "members-only", "authentication", "403", "forbidden")):
        return (
            "This link requires authentication, is private/restricted, or blocks automated access. "
            "DOCstudioPro does not bypass logins or access controls."
        )
    if any(tok in low for tok in ("captcha", "verify you are human", "bot", "rate-limit", "429")):
        return "The site returned an anti-bot/CAPTCHA or rate-limit gate. DOCstudioPro will not bypass it."
    if "unsupported url" in low:
        return "This URL is not a direct media file and is not supported by yt-dlp."
    return f"Could not extract media from URL: {err_msg.strip() or 'Unknown error.'}"


def _open_safe_stream(url: str, max_bytes: int = MAX_DOWNLOAD_BYTES) -> Tuple[requests.Response, str]:
    """Perform streaming GET with manual redirect validation to prevent SSRF via redirects."""
    current = validate_media_url(url)
    headers = {"User-Agent": "DOCstudioPro/2.4 (+local-media-converter)"}
    for _ in range(MAX_REDIRECTS + 1):
        resp = requests.get(
            current,
            stream=True,
            allow_redirects=False,
            timeout=REQUEST_TIMEOUT_SEC,
            headers=headers,
        )
        if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("Location")
            resp.close()
            if not location:
                raise RuntimeError("Redirect response was missing a Location header.")
            current = validate_media_url(urljoin(current, location))
            continue

        if resp.status_code >= 400:
            code = resp.status_code
            resp.close()
            if code in (401, 403):
                raise ValueError(f"Access denied (HTTP {code}). This URL may be private or restricted.")
            if code == 429:
                raise ValueError("The site rate-limited the request (HTTP 429). Please try again later.")
            raise RuntimeError(f"Download failed with HTTP {code}.")

        content_len = resp.headers.get("Content-Length")
        if content_len and content_len.isdigit() and int(content_len) > max_bytes:
            resp.close()
            raise ValueError(f"File exceeds the {max_bytes // (1024 * 1024)} MB safety limit.")

        return resp, current

    raise RuntimeError("Too many redirects while fetching the URL.")


def _ext_from_content_type(content_type: str, url: str) -> str:
    """Guess a safe local file extension from HTTP Content-Type or URL path."""
    path_ext = os.path.splitext(urlparse(url).path or "")[1].lower().lstrip(".")
    if path_ext in DIRECT_MEDIA_EXTENSIONS:
        return path_ext

    ct = (content_type or "").split(";")[0].strip().lower()
    ct_map = {
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "audio/wav": "wav",
        "audio/x-wav": "wav",
        "audio/flac": "flac",
        "audio/mp4": "m4a",
        "audio/aac": "aac",
        "audio/ogg": "ogg",
        "audio/opus": "opus",
        "audio/webm": "webm",
        "video/mp4": "mp4",
        "video/webm": "webm",
        "video/quicktime": "mov",
        "video/x-matroska": "mkv",
        "video/x-msvideo": "avi",
    }
    return ct_map.get(ct, "mp4")


def download_and_convert_url_to_audio(
    url: str,
    output_format: str = "mp3",
    output_filename: Optional[str] = None,
    bitrate_kbps: int = 192,
    sample_rate: Optional[int] = 44100,
    channels: Optional[int] = 2,
    wav_bit_depth: int = 16,
    flac_compression_level: int = 5,
    normalize_volume: bool = False,
    timeout_seconds: int = 600,
) -> Dict[str, Any]:
    """
    Download a direct public non-DRM media URL or public non-DRM page (via yt-dlp)
    and convert its audio track to MP3, WAV, or FLAC using FFmpeg.
    """
    clean_url = validate_media_url(url)

    ffmpeg_exe = get_ffmpeg_executable()
    if not ffmpeg_exe:
        raise RuntimeError(
            "FFmpeg is not available. Install `imageio-ffmpeg` (`pip install imageio-ffmpeg`) or system FFmpeg."
        )

    fmt = (output_format or "mp3").strip().lower().lstrip(".")
    if fmt not in OUTPUT_FORMAT_META:
        raise ValueError(f"Unsupported output format '{output_format}'. Choose from: {', '.join(OUTPUT_FORMAT_META)}.")

    with tempfile.TemporaryDirectory(prefix="docstudio_url2audio_") as tmp_dir:
        title: Optional[str] = None
        uploader: Optional[str] = None
        source_kind = "direct"
        downloaded_path: Optional[str] = None
        source_webpage = clean_url

        if is_direct_media_url(clean_url):
            resp, final_url = _open_safe_stream(clean_url)
            try:
                ct = (resp.headers.get("Content-Type") or "").lower()
                if ct.startswith("text/html"):
                    # Direct extension returned HTML — fall through to yt-dlp below
                    resp.close()
                else:
                    ext = _ext_from_content_type(ct, final_url)
                    downloaded_path = os.path.join(tmp_dir, f"source.{ext}")
                    total = 0
                    with open(downloaded_path, "wb") as f:
                        for chunk in resp.iter_content(chunk_size=65536):
                            if not chunk:
                                continue
                            total += len(chunk)
                            if total > MAX_DOWNLOAD_BYTES:
                                raise ValueError(
                                    f"Download exceeded the {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB safety limit."
                                )
                            f.write(chunk)
                    title = os.path.splitext(os.path.basename(urlparse(final_url).path or ""))[0] or "web_audio"
                    source_webpage = final_url
            finally:
                resp.close()

        if downloaded_path is None:
            yt_ok, yt_msg = check_ytdlp_availability()
            if not yt_ok:
                raise RuntimeError(yt_msg)

            import yt_dlp  # type: ignore
            from yt_dlp.utils import DownloadError  # type: ignore

            source_kind = "yt-dlp"
            out_tmpl = os.path.join(tmp_dir, "downloaded.%(ext)s")
            ydl_opts: Dict[str, Any] = {
                "format": "bestaudio/best",
                "outtmpl": out_tmpl,
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
                "socket_timeout": REQUEST_TIMEOUT_SEC,
                "max_filesize": MAX_DOWNLOAD_BYTES,
                "ffmpeg_location": ffmpeg_exe,
                "retries": 2,
                "ignoreerrors": False,
                "restrictfilenames": True,
                # Do NOT load browser cookies, impersonate browsers, or bypass DRM/gates.
            }

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(clean_url, download=False)
                    if not info:
                        raise RuntimeError("No media information returned for this URL.")
                    if info.get("_type") == "playlist":
                        entries = [e for e in (info.get("entries") or []) if e]
                        if not entries:
                            raise RuntimeError("Playlist contains no downloadable public items.")
                        info = entries[0]
                    if info.get("drm"):
                        raise ValueError("This media stream is DRM-protected and cannot be downloaded.")

                    title = info.get("title") or None
                    uploader = info.get("uploader") or info.get("channel") or None
                    source_webpage = info.get("webpage_url") or clean_url
                    target_dl_url = info.get("webpage_url") or info.get("url") or clean_url
                    ydl.download([target_dl_url])
            except DownloadError as exc:
                raise RuntimeError(_friendly_extraction_error(str(exc))) from exc

            # Locate downloaded file inside temp directory
            files = [
                os.path.join(tmp_dir, name)
                for name in os.listdir(tmp_dir)
                if name.startswith("downloaded.") and not name.endswith(".part")
            ]
            if not files:
                raise RuntimeError("No audio or video file was downloaded from this URL.")
            downloaded_path = max(files, key=os.path.getsize)

        final_name = (
            sanitize_audio_filename(output_filename, target_ext=OUTPUT_FORMAT_META[fmt]["ext"], default_name="web_audio")
            if output_filename and output_filename.strip()
            else _safe_filename_from_url_or_title(title, source_webpage, OUTPUT_FORMAT_META[fmt]["ext"])
        )

        # Ensure input has readable audio before encoding
        src_probe = probe_video_info(downloaded_path)
        if not src_probe.get("has_audio"):
            raise ValueError("The media at this URL does not contain an audio track.")

        res = convert_video_to_audio(
            video_path=downloaded_path,
            filename=os.path.basename(downloaded_path),
            output_format=fmt,
            output_filename=final_name,
            bitrate_kbps=bitrate_kbps,
            sample_rate=sample_rate,
            channels=channels,
            wav_bit_depth=wav_bit_depth,
            flac_compression_level=flac_compression_level,
            normalize_volume=normalize_volume,
            id3_title=title,
            id3_artist=uploader,
            timeout_seconds=timeout_seconds,
        )
        res["title"] = title or os.path.splitext(final_name)[0]
        res["uploader"] = uploader
        res["source_url"] = source_webpage
        res["source_kind"] = source_kind
        return res


__all__ = [
    "BITRATE_OPTIONS",
    "DIRECT_AUDIO_EXTENSIONS",
    "OUTPUT_FORMAT_META",
    "SAMPLE_RATE_OPTIONS",
    "check_ffmpeg_availability",
    "check_ytdlp_availability",
    "download_and_convert_url_to_audio",
    "format_timestamp",
    "is_direct_media_url",
    "validate_media_url",
]
