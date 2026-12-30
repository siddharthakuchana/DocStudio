import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"
import io
import streamlit as st

from converter import (
    convert_latex_to_docx,
    convert_docx_to_pdf,
    convert_pdf_to_docx,
    process_pdf_to_pdf,
    sanitize_filename
)
from validator import validate_latex
from pdf_splitter import (
    get_pdf_page_count,
    split_pdf_to_single_pages,
    extract_pdf_pages
)
from compressor import (
    compress_file,
    format_size
)
from pdf_joiner import (
    get_file_info,
    merge_files,
    get_pdf_info
)
from pdf_security import (
    encrypt_pdf,
    decrypt_pdf,
    watermark_pdf,
    get_pdf_metadata,
    update_pdf_metadata,
    strip_pdf_metadata
)
from pdf_organizer import (
    rotate_pdf_pages,
    reorder_and_delete_pages,
    add_page_numbers
)
from pdf_to_images import convert_pdf_to_images
from pdf_comparator import compare_pdfs
from pdf_extractor_ocr import (
    extract_native_text,
    extract_ocr_text,
    check_ocr_availability
)
from pdf_audio import (
    extract_text_for_speech,
    generate_speech_audio,
    GTTS_AVAILABLE
)
from video_to_audio import (
    BITRATE_OPTIONS,
    SAMPLE_RATE_OPTIONS,
    SUPPORTED_VIDEO_EXTENSIONS,
    check_ffmpeg_availability,
    convert_video_to_audio,
    convert_video_to_mp3,
    format_timestamp,
    parse_timestamp,
    probe_video_bytes,
    sanitize_audio_filename,
    sanitize_mp3_filename,
)
from image_resizer import (
    MAX_DIMENSION_PX,
    OUTPUT_FORMATS as IMG_OUTPUT_FORMATS,
    RESAMPLING_FILTERS as IMG_RESAMPLING_FILTERS,
    SIZE_PRESETS as IMG_SIZE_PRESETS,
    SUPPORTED_IMAGE_EXTENSIONS,
    inspect_image_bytes,
    resize_image_bytes,
    sanitize_image_filename,
)
from audio_extender import (
    AUDIO_OUTPUT_META,
    SUPPORTED_AUDIO_INPUT_EXTENSIONS,
    extend_audio_with_silence,
    normalize_audio_format,
    probe_audio_bytes,
    sanitize_extended_filename,
)
from url_to_audio import (
    check_ytdlp_availability,
    download_and_convert_url_to_audio,
    validate_media_url,
)
from latex_studio import (
    FORMULA_CATALOG,
    render_latex_equation_image,
    validate_bibtex_entry,
    MATPLOTLIB_AVAILABLE
)


# ==============================================================================
# PAGE CONFIGURATION
# ==============================================================================

st.set_page_config(
    page_title="DOCstudioPro — Document & PDF Power Suite",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==============================================================================
# FEATURE CONSTANTS & STATE MANAGEMENT
# ==============================================================================

FEATURE_JOINER = "DocMerge · Universal File Merger"
FEATURE_SPLITTER = "PageSlicer · PDF Page Splitter & Slicer"
FEATURE_ORGANIZER = "PageForge · Rotate, Reorder & Number"
FEATURE_SECURITY = "GuardPDF · Protect, Watermark & Scrub"
FEATURE_RASTER = "PixelRender · High-Res PDF to Images"
FEATURE_IMG_RESIZE = "PixelScale · Image Resizer (W × H px)"
FEATURE_DIFF = "DiffVision · Visual PDF Comparator"
FEATURE_EXTRACTOR = "TextScope · OCR & Text Extraction"
FEATURE_AUDIO = "AudioDoc · PDF Voice Narration"
FEATURE_VIDEO_AUDIO = "VideoMP3 · Video to Audio MP3 Converter"
FEATURE_AUDIO_EXTEND = "AudioPad · Extend Song with Silence"
FEATURE_URL_AUDIO = "LinkAudio · Public URL to Audio (MP3 / WAV / FLAC)"
FEATURE_COMPRESSOR = "OptiCompress · File Stream Optimizer"
FEATURE_DOCMORPH = "DocConvert · PDF ⇄ Word & PDF Renamer"
FEATURE_LATEX = "TeXPublish · LaTeX Documents & Math Studio"

ALL_FEATURES = [
    FEATURE_JOINER,
    FEATURE_SPLITTER,
    FEATURE_ORGANIZER,
    FEATURE_SECURITY,
    FEATURE_RASTER,
    FEATURE_IMG_RESIZE,
    FEATURE_DIFF,
    FEATURE_EXTRACTOR,
    FEATURE_AUDIO,
    FEATURE_VIDEO_AUDIO,
    FEATURE_AUDIO_EXTEND,
    FEATURE_URL_AUDIO,
    FEATURE_COMPRESSOR,
    FEATURE_DOCMORPH,
    FEATURE_LATEX
]

# Initialize persistent session state
if "current_tool" not in st.session_state:
    st.session_state.current_tool = FEATURE_JOINER

if "docx_file" not in st.session_state:
    st.session_state.docx_file = None

if "pdf_file" not in st.session_state:
    st.session_state.pdf_file = None

if "compression_result" not in st.session_state:
    st.session_state.compression_result = None

# PDF Joiner State
if "joiner_queue" not in st.session_state:
    st.session_state.joiner_queue = []

if "joiner_seen_uids" not in st.session_state:
    st.session_state.joiner_seen_uids = set()

if "joiner_result" not in st.session_state:
    st.session_state.joiner_result = None

if "uploader_round" not in st.session_state:
    st.session_state.uploader_round = 0

st.session_state.setdefault("video_audio_sig", None)
st.session_state.setdefault("video_audio_probe", None)
st.session_state.setdefault("video_audio_probe_error", None)
st.session_state.setdefault("video_audio_result", None)
st.session_state.setdefault("px_scale_sig", None)
st.session_state.setdefault("px_scale_info", None)
st.session_state.setdefault("px_scale_result", None)
st.session_state.setdefault("px_scale_jpeg_result", None)
st.session_state.setdefault("px_scale_w", 3000)
st.session_state.setdefault("px_scale_h", 3000)
st.session_state.setdefault("px_scale_lock", False)
st.session_state.setdefault("audiopad_sig", None)
st.session_state.setdefault("audiopad_probe", None)
st.session_state.setdefault("audiopad_probe_error", None)
st.session_state.setdefault("audiopad_result", None)
st.session_state.setdefault("audiopad_target_str", "04:00")
st.session_state.setdefault("audiopad_extra_str", "00:30")
st.session_state.setdefault("link_audio_result", None)
st.session_state.setdefault("view_mode", "hub")

# Single source of truth for all 15 tools grouped into 4 clear categories
ENGINE_CATEGORIES = [
    ("PDF & Documents", "Assemble, edit, secure, compare, and inspect PDFs."),
    ("Convert & Publish", "Convert office formats, compress files, and typeset LaTeX."),
    ("Images", "Render PDF pages to images or resize images to exact pixels."),
    ("Audio & Video", "Narrate PDFs, extract audio, extend silence, or convert public links."),
]

ENGINE_CATALOG = [
    # PDF & Documents
    {
        "id": FEATURE_JOINER,
        "slug": "joiner",
        "name": "DocMerge",
        "category": "PDF & Documents",
        "tag": "MERGE",
        "hint": "Merge PDFs & images",
        "desc": "Join PDFs and images (JPG, PNG, WEBP, TIFF) into one PDF or image archive.",
    },
    {
        "id": FEATURE_SPLITTER,
        "slug": "splitter",
        "name": "PageSlicer",
        "category": "PDF & Documents",
        "tag": "SPLIT",
        "hint": "Split PDF or extract range",
        "desc": "Divide multi-page PDFs into single-page ZIPs or extract custom page ranges.",
    },
    {
        "id": FEATURE_ORGANIZER,
        "slug": "organizer",
        "name": "PageForge",
        "category": "PDF & Documents",
        "tag": "ORGANIZE",
        "hint": "Rotate, reorder & number",
        "desc": "Rotate pages, reorder or delete sheets, and stamp dynamic page numbers.",
    },
    {
        "id": FEATURE_SECURITY,
        "slug": "security",
        "name": "GuardPDF",
        "category": "PDF & Documents",
        "tag": "SECURITY",
        "hint": "Lock, unlock, watermark & scrub",
        "desc": "AES password protection, unlocking, watermarks, and metadata privacy scrubbing.",
    },
    {
        "id": FEATURE_DIFF,
        "slug": "diff",
        "name": "DiffVision",
        "category": "PDF & Documents",
        "tag": "COMPARE",
        "hint": "Side-by-side PDF diff",
        "desc": "Compare two PDF versions with pixel diff highlights, metrics, and ZIP reports.",
    },
    {
        "id": FEATURE_EXTRACTOR,
        "slug": "extractor",
        "name": "TextScope",
        "category": "PDF & Documents",
        "tag": "TEXT / OCR",
        "hint": "Extract text or run OCR",
        "desc": "Extract digital text or OCR scanned PDFs; export to Markdown and plain text.",
    },
    # Convert & Publish
    {
        "id": FEATURE_DOCMORPH,
        "slug": "docmorph",
        "name": "DocConvert",
        "category": "Convert & Publish",
        "tag": "PDF ⇄ WORD",
        "hint": "PDF ⇄ Word & rename",
        "desc": "Convert PDF to Word (.docx), Word to PDF, or clean & rename PDFs.",
    },
    {
        "id": FEATURE_COMPRESSOR,
        "slug": "comp",
        "name": "OptiCompress",
        "category": "Convert & Publish",
        "tag": "COMPRESS",
        "hint": "Shrink PDFs & images",
        "desc": "Compress PDFs and images to a target KB/MB size or quality percentage.",
    },
    {
        "id": FEATURE_LATEX,
        "slug": "latex",
        "name": "TeXPublish",
        "category": "Convert & Publish",
        "tag": "LATEX",
        "hint": "LaTeX, math & BibTeX",
        "desc": "Convert LaTeX to Word/PDF, render equations to 300 DPI PNG, and validate BibTeX.",
    },
    # Images
    {
        "id": FEATURE_RASTER,
        "slug": "raster",
        "name": "PixelRender",
        "category": "Images",
        "tag": "PDF → IMG",
        "hint": "PDF pages → images",
        "desc": "Export PDF pages as PNG, JPEG, WEBP, or TIFF images at 72–300 DPI.",
    },
    {
        "id": FEATURE_IMG_RESIZE,
        "slug": "img_resize",
        "name": "PixelScale",
        "category": "Images",
        "tag": "RESIZE PX",
        "hint": "Resize W × H px (+ JPEG)",
        "desc": "Resize images to exact dimensions (e.g. 3000 × 3000 px) with pad, crop, or stretch and optional JPEG copy.",
    },
    # Audio & Video
    {
        "id": FEATURE_AUDIO,
        "slug": "audio",
        "name": "AudioDoc",
        "category": "Audio & Video",
        "tag": "PDF → MP3",
        "hint": "PDF → spoken narration",
        "desc": "Turn PDF text into spoken MP3 audio with accent and pace controls.",
    },
    {
        "id": FEATURE_VIDEO_AUDIO,
        "slug": "video_audio",
        "name": "VideoMP3",
        "category": "Audio & Video",
        "tag": "VIDEO → AUDIO",
        "hint": "Video → MP3 / WAV / FLAC",
        "desc": "Extract audio from MP4, MOV, MKV, AVI, or WEBM into MP3, or WAV/FLAC via dialog.",
    },
    {
        "id": FEATURE_AUDIO_EXTEND,
        "slug": "audio_extend",
        "name": "AudioPad",
        "category": "Audio & Video",
        "tag": "PAD SILENCE",
        "hint": "Extend song w/ silence",
        "desc": "Append blank silence to the end of a song to reach a target length, with optional fade-out.",
    },
    {
        "id": FEATURE_URL_AUDIO,
        "slug": "url_audio",
        "name": "LinkAudio",
        "category": "Audio & Video",
        "tag": "URL → AUDIO",
        "hint": "Public URL → MP3/WAV/FLAC",
        "desc": "Download audio from direct public media links or non-DRM pages (no Spotify/DRM).",
    },
]

ENGINE_BY_ID = {item["id"]: item for item in ENGINE_CATALOG}
st.session_state.setdefault("quick_jump_tool", st.session_state.current_tool)


# State synchronization callbacks for navigation
def set_active_tool(tool_name):
    """Open the focused workspace for the chosen tool."""
    st.session_state.current_tool = tool_name
    st.session_state.quick_jump_tool = tool_name
    st.session_state.view_mode = "tool"


def open_hub():
    """Return to the categorized All Tools overview."""
    st.session_state.view_mode = "hub"


def _on_quick_jump():
    """Switch tool from the compact workspace top bar."""
    chosen = st.session_state.quick_jump_tool
    if chosen:
        st.session_state.current_tool = chosen
        st.session_state.view_mode = "tool"


@st.dialog("Convert to WAV or FLAC", width="medium", icon=":material/audio_file:")
def open_lossless_export_dialog(
    video_bytes: bytes,
    source_filename: str,
    default_base_name: str,
    sample_rate,
    channels,
    start_time,
    end_time,
    normalize_volume: bool,
    id3_title,
    id3_artist,
    id3_album,
):
    """Modal dialog for exporting lossless WAV or FLAC audio from the uploaded video."""
    st.write("Choose a lossless format for the extracted audio track.")
    chosen_label = st.segmented_control(
        "Output format",
        options=["WAV (Uncompressed PCM)", "FLAC (Lossless compressed)"],
        default="WAV (Uncompressed PCM)",
        key="vid_lossless_dlg_format",
    )
    is_flac = bool(chosen_label and chosen_label.startswith("FLAC"))
    target_fmt = "flac" if is_flac else "wav"

    wav_bit_depth = 16
    flac_level = 5
    if is_flac:
        flac_level = st.slider(
            "FLAC compression level",
            min_value=0,
            max_value=12,
            value=5,
            key="vid_lossless_dlg_flac_level",
            help="0 = fastest encoding, 5 = balanced (default), 12 = smallest lossless file.",
        )
    else:
        depth_label = st.segmented_control(
            "WAV bit depth",
            options=["16-bit PCM (CD quality)", "24-bit PCM (Studio)"],
            default="16-bit PCM (CD quality)",
            key="vid_lossless_dlg_wav_depth",
        )
        wav_bit_depth = 24 if (depth_label and depth_label.startswith("24")) else 16

    raw_name = st.text_input(
        "Output file name",
        value=default_base_name,
        key=f"vid_lossless_dlg_name_{source_filename}_{len(video_bytes)}",
    )
    final_name = sanitize_audio_filename(raw_name, target_ext=target_fmt, default_name=default_base_name)
    st.caption(f"Output file: `{final_name}`")

    inherited = [
        "Keep original sample rate" if sample_rate is None else f"{sample_rate:,} Hz",
        "Stereo" if channels == 2 else ("Mono" if channels == 1 else "Original channels"),
    ]
    if start_time is not None or end_time is not None:
        st_txt = format_timestamp(start_time or 0.0)
        en_txt = format_timestamp(end_time) if end_time is not None else "end"
        inherited.append(f"Trim: {st_txt} – {en_txt}")
    if normalize_volume:
        inherited.append("Loudness normalized")
    st.caption("Inherits settings: " + " · ".join(inherited))

    btn_cancel, btn_convert = st.columns(2)
    with btn_cancel:
        if st.button("Cancel", width="stretch", key="vid_lossless_dlg_cancel"):
            st.rerun()
    with btn_convert:
        if st.button(
            f"Convert to {target_fmt.upper()}",
            type="primary",
            icon=":material/graphic_eq:",
            width="stretch",
            key="vid_lossless_dlg_submit",
        ):
            try:
                with st.spinner(f"Encoding lossless {target_fmt.upper()} audio..."):
                    conv_res = convert_video_to_audio(
                        video_bytes=video_bytes,
                        filename=source_filename,
                        output_format=target_fmt,
                        output_filename=final_name,
                        sample_rate=sample_rate,
                        channels=channels,
                        wav_bit_depth=wav_bit_depth,
                        flac_compression_level=flac_level,
                        start_time=start_time,
                        end_time=end_time,
                        normalize_volume=normalize_volume,
                        id3_title=id3_title or None,
                        id3_artist=id3_artist or None,
                        id3_album=id3_album or None,
                    )
                st.session_state.video_audio_result = conv_res
                st.rerun()
            except Exception as exc:
                st.error(f"{target_fmt.upper()} conversion failed: {exc}")


# ==============================================================================
# UNSLOP GRAPHITE WORKBENCH CSS (heydamir/unslop)
# ==============================================================================

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Geist:wght@300;400;500;600&family=Geist+Mono:wght@400;500&display=swap');

    html, body, [class*="css"], .stApp {
        font-family: 'Geist', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
        background-color: #141415 !important;
        color: #ededed !important;
    }

    /* Studio Workstation Header */
    .studio-hero {
        background: #19191b;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 24px 28px;
        margin-bottom: 20px;
    }

    .studio-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background: #232325;
        border: 1px solid rgba(255, 255, 255, 0.12);
        color: #a1a1a6;
        font-family: 'Geist Mono', monospace;
        font-size: 0.72rem;
        font-weight: 500;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        padding: 3px 10px;
        border-radius: 6px;
        margin-bottom: 12px;
    }

    .studio-title {
        font-size: 1.85rem;
        font-weight: 600;
        letter-spacing: -0.02em;
        margin: 0 0 6px 0;
        color: #ffffff;
    }

    .studio-subtitle {
        font-size: 0.92rem;
        color: #a1a1a6;
        line-height: 1.5;
        margin: 0;
    }

    /* Unslop Tool Cards */
    .studio-card {
        border-radius: 12px;
        padding: 14px 16px;
        background: #19191b;
        border: 1px solid rgba(255, 255, 255, 0.08);
        transition: border-color 0.15s ease, background 0.15s ease;
        margin-bottom: 8px;
        min-height: 110px;
    }

    .studio-card:hover {
        border-color: rgba(255, 255, 255, 0.18);
        background: #1e1e21;
    }

    .studio-card.active {
        border: 1px solid rgba(255, 255, 255, 0.28) !important;
        background: #232325 !important;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.1) !important;
    }

    .mono-tag {
        font-family: 'Geist Mono', monospace;
        font-size: 0.65rem;
        font-weight: 500;
        padding: 2px 6px;
        border-radius: 4px;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        background: #232325;
        border: 1px solid rgba(255, 255, 255, 0.08);
        color: #a1a1a6;
        float: right;
    }

    .studio-card-title {
        font-size: 0.95rem;
        font-weight: 600;
        color: #ffffff;
        margin: 2px 0 6px 0;
    }

    .studio-card-desc {
        font-size: 0.8rem;
        color: #a1a1a6;
        line-height: 1.4;
        margin: 0;
    }

    /* Streamlit Containers Border Theme */
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: rgba(255, 255, 255, 0.08) !important;
        background: #19191b !important;
        border-radius: 14px !important;
    }

    /* Primary button: crisp off-white with dark text */
    button[kind="primary"] {
        background: #ededed !important;
        border: 1px solid rgba(255, 255, 255, 0.2) !important;
        color: #141415 !important;
        font-weight: 500 !important;
        border-radius: 8px !important;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.3) !important;
        transition: background 0.15s ease !important;
    }
    button[kind="primary"]:hover {
        background: #ffffff !important;
        color: #000000 !important;
    }

    /* Secondary button: subtle raised graphite */
    button[kind="secondary"] {
        background: #232325 !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        color: #d4d4d8 !important;
        font-weight: 500 !important;
        border-radius: 8px !important;
        transition: background 0.15s ease, border-color 0.15s ease !important;
    }
    button[kind="secondary"]:hover {
        background: #2b2b2f !important;
        border-color: rgba(255, 255, 255, 0.16) !important;
        color: #ffffff !important;
    }

    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background-color: #0f0f10 !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08) !important;
    }

    /* Metric values in tabular monospace */
    div[data-testid="stMetricValue"] {
        font-family: 'Geist Mono', monospace !important;
        font-variant-numeric: tabular-nums !important;
        color: #ffffff !important;
        font-weight: 600 !important;
    }
</style>
""", unsafe_allow_html=True)


# ==============================================================================
# SIDEBAR NAVIGATION (GROUPED BY CATEGORY)
# ==============================================================================

with st.sidebar:
    st.markdown("### DOCstudioPro")
    st.caption("15 local tools · 4 categories")

    st.button(
        "All tools (Home)",
        icon=":material/apps:",
        key="sidebar_btn_home",
        type="primary" if st.session_state.view_mode == "hub" else "secondary",
        width="stretch",
        on_click=open_hub,
    )

    sidebar_query = st.text_input(
        "Find a tool",
        placeholder="Search (e.g. mp3, 3000, ocr)...",
        key="sidebar_tool_search",
        label_visibility="collapsed",
    ).strip().lower()

    st.markdown("---")
    active_meta = ENGINE_BY_ID.get(st.session_state.current_tool, ENGINE_CATALOG[0])

    for cat_name, _ in ENGINE_CATEGORIES:
        cat_items = [
            item for item in ENGINE_CATALOG
            if item["category"] == cat_name
            and (
                not sidebar_query
                or sidebar_query in item["name"].lower()
                or sidebar_query in item["hint"].lower()
                or sidebar_query in item["desc"].lower()
                or sidebar_query in item["tag"].lower()
                or sidebar_query in cat_name.lower()
            )
        ]
        if not cat_items:
            continue
        is_expanded = bool(
            sidebar_query
            or (st.session_state.view_mode == "tool" and active_meta["category"] == cat_name)
            or (st.session_state.view_mode == "hub" and cat_name in ("Audio & Video", "PDF & Documents"))
        )
        with st.expander(f"{cat_name} ({len(cat_items)})", expanded=is_expanded):
            for item in cat_items:
                is_cur = (
                    st.session_state.view_mode == "tool"
                    and st.session_state.current_tool == item["id"]
                )
                st.button(
                    f"{'● ' if is_cur else ''}{item['name']} — {item['hint']}",
                    key=f"sidebar_btn_{item['id'][:10]}",
                    type="primary" if is_cur else "secondary",
                    width="stretch",
                    help=item["desc"],
                    on_click=set_active_tool,
                    args=(item["id"],),
                )

    st.markdown("---")
    if st.button("Clear all session caches", icon=":material/delete_sweep:", width="stretch", key="sidebar_clear_cache"):
        st.session_state.docx_file = None
        st.session_state.pdf_file = None
        st.session_state.compression_result = None
        st.session_state.joiner_queue = []
        st.session_state.joiner_seen_uids = set()
        st.session_state.joiner_result = None
        st.session_state.video_audio_sig = None
        st.session_state.video_audio_probe = None
        st.session_state.video_audio_probe_error = None
        st.session_state.video_audio_result = None
        st.session_state.px_scale_sig = None
        st.session_state.px_scale_info = None
        st.session_state.px_scale_result = None
        st.session_state.px_scale_jpeg_result = None
        st.session_state.audiopad_sig = None
        st.session_state.audiopad_probe = None
        st.session_state.audiopad_probe_error = None
        st.session_state.audiopad_result = None
        st.session_state.link_audio_result = None
        st.success("Session reset!")
        st.rerun()


# ==============================================================================
# HOME HUB VIEW (ORGANIZED BY CATEGORY) OR FOCUSED WORKSPACE BAR
# ==============================================================================

if st.session_state.view_mode == "hub":
    st.markdown("""
    <div class="studio-hero">
        <div class="studio-badge">Local Engineering Suite · 15 Tools · 4 Categories</div>
        <div class="studio-title">DOCstudioPro</div>
        <div class="studio-subtitle">
            Pick a category or search below, then open any tool into its own focused workspace.
            Everything runs locally with zero cloud leakage.
        </div>
    </div>
    """, unsafe_allow_html=True)

    f_col1, f_col2 = st.columns([3, 2])
    with f_col1:
        cat_filter = st.segmented_control(
            "Filter by category",
            options=["All"] + [c[0] for c in ENGINE_CATEGORIES],
            default="All",
            key="hub_category",
            label_visibility="collapsed",
        ) or "All"
    with f_col2:
        hub_query = st.text_input(
            "Search tools",
            placeholder="Search tools (e.g. mp3, wav, 3000, silence, ocr)...",
            key="hub_tool_search",
            label_visibility="collapsed",
        ).strip().lower()

    shown_any = False
    for cat_name, cat_desc in ENGINE_CATEGORIES:
        if cat_filter != "All" and cat_name != cat_filter:
            continue
        cat_items = [
            item for item in ENGINE_CATALOG
            if item["category"] == cat_name
            and (
                not hub_query
                or hub_query in item["name"].lower()
                or hub_query in item["hint"].lower()
                or hub_query in item["desc"].lower()
                or hub_query in item["tag"].lower()
                or hub_query in cat_name.lower()
            )
        ]
        if not cat_items:
            continue
        shown_any = True
        st.markdown(f"#### {cat_name}")
        st.caption(cat_desc)

        for row_start in range(0, len(cat_items), 3):
            row_items = cat_items[row_start:row_start + 3]
            cols = st.columns(3)
            for col, item in zip(cols, row_items):
                with col:
                    is_act = (st.session_state.current_tool == item["id"])
                    card_cls = "studio-card active" if is_act else "studio-card"
                    st.markdown(f"""
                    <div class="{card_cls}">
                        <span class="mono-tag">{item['tag']}</span>
                        <div class="studio-card-title">{item['name']}</div>
                        <p class="studio-card-desc">{item['desc']}</p>
                    </div>
                    """, unsafe_allow_html=True)
                    st.button(
                        f"Open {item['name']}",
                        key=f"btn_hub_{item['slug']}",
                        type="primary" if is_act else "secondary",
                        width="stretch",
                        on_click=set_active_tool,
                        args=(item["id"],),
                    )
        st.markdown("")

    if not shown_any:
        st.info(f"No tools matched `{hub_query}`. Clear the search or choose **All**.", icon=":material/search_off:")

    # Stop here on the hub so only the clean directory shows without a stacked tool below
    st.stop()

# Focused workspace top bar (replaces the cluttered 15-card stack)
if st.session_state.quick_jump_tool != st.session_state.current_tool:
    st.session_state.quick_jump_tool = st.session_state.current_tool

active_meta = ENGINE_BY_ID.get(st.session_state.current_tool, ENGINE_CATALOG[0])
nav_c1, nav_c2, nav_c3 = st.columns([1.2, 4.0, 1.8])
with nav_c1:
    st.button(
        "All tools",
        icon=":material/arrow_back:",
        key="workspace_back_home",
        width="stretch",
        on_click=open_hub,
    )
with nav_c2:
    st.selectbox(
        "Switch tool",
        options=ALL_FEATURES,
        key="quick_jump_tool",
        label_visibility="collapsed",
        format_func=lambda fid: f"{ENGINE_BY_ID[fid]['category']}  ·  {ENGINE_BY_ID[fid]['name']} — {ENGINE_BY_ID[fid]['hint']}",
        on_change=_on_quick_jump,
    )
with nav_c3:
    st.caption(f"Category: **{active_meta['category']}**")

st.markdown("---")


# ==============================================================================
# TOOL 1: DOCMERGE (MULTI-FILE JOINER & SYNTHESIZER)
# ==============================================================================

if st.session_state.current_tool == FEATURE_JOINER:
    st.header("DocMerge · Multi-File Synthesizer")
    st.markdown(
        "Join **PDFs, JPEGs, PNGs, WEBPs, BMPs, or TIFFs** into a unified document or image package. "
        "Upload files individually or in batches, arrange their order, and **choose your preferred extraction format**."
    )

    with st.container(border=True):
        up_h1, up_h2 = st.columns([3, 1])
        with up_h1:
            st.markdown("#### Select or Drag Files to Join")
            st.caption("Supports **PDF, JPEG, PNG, WEBP, TIFF, BMP** documents and images.")
        with up_h2:
            if st.button("Add More Files", key="btn_add_more_files_top", use_container_width=True):
                st.session_state.uploader_round += 1
                st.rerun()

        uploaded_join_files = st.file_uploader(
            "Select files to join (PDF, Images)",
            type=["pdf", "png", "jpg", "jpeg", "webp", "bmp", "tiff", "tif"],
            accept_multiple_files=True,
            key=f"pdf_joiner_uploader_{st.session_state.uploader_round}",
            label_visibility="collapsed"
        )

    if uploaded_join_files:
        for f in uploaded_join_files:
            uid = f"{f.name}_{f.size}"
            if uid not in st.session_state.joiner_seen_uids:
                f_bytes = f.getvalue()
                info = get_file_info(f_bytes, filename=f.name)
                st.session_state.joiner_queue.append({
                    "uid": uid,
                    "filename": f.name,
                    "bytes": f_bytes,
                    "size_bytes": f.size,
                    "file_type": info["file_type"],
                    "format_label": info["format_label"],
                    "pages": info["page_count"],
                    "dimensions": info.get("dimensions"),
                    "valid": info["valid"],
                    "error": info["error"]
                })
                st.session_state.joiner_seen_uids.add(uid)

    queue = st.session_state.joiner_queue

    if not queue:
        st.info("🛰️ Ready for documents. Upload one or more **PDFs or Images** above to launch the joiner.")
    else:
        st.success(f"✅ **{len(queue)} file(s) currently in queue.** Use **➕ Add More Files** above to append additional items.")

        total_q_files = len(queue)
        total_q_pages = sum(item["pages"] for item in queue if item["valid"])
        total_q_size = sum(item["size_bytes"] for item in queue)

        with st.container(border=True):
            m_c1, m_c2, m_c3, m_c4 = st.columns(4)
            with m_c1:
                st.metric("📁 Files in Queue", f"{total_q_files} item(s)")
            with m_c2:
                st.metric("📄 Total Page Mass", f"{total_q_pages} page(s)")
            with m_c3:
                st.metric("📦 Combined Size", format_size(total_q_size))
            with m_c4:
                valid_count = sum(1 for item in queue if item["valid"])
                st.metric("⚡ Status", f"{valid_count}/{total_q_files} Valid")

        st.markdown("### 📋 Document Merge Sequence")
        st.caption("Arrange files in your exact preferred reading sequence using ⬆️ Up and ⬇️ Down buttons.")

        for idx, item in enumerate(queue):
            with st.container(border=True):
                col_ord, col_det, col_up, col_dn, col_rm = st.columns([1, 6, 1.2, 1.2, 1.2])
                with col_ord:
                    st.markdown(f"#### `#{idx + 1}`")
                with col_det:
                    is_pdf_item = (item["file_type"] == "pdf")
                    icon = "📄" if is_pdf_item else "🖼️"
                    st.markdown(f"**{icon} {item['filename']}** `{item.get('format_label', 'FILE')}`")
                    if item["valid"]:
                        if is_pdf_item:
                            st.caption(f"Type: **PDF Document** | Pages: **{item['pages']}** | Size: **{format_size(item['size_bytes'])}**")
                        else:
                            dims = item.get("dimensions")
                            dim_str = f"{dims[0]}x{dims[1]} px" if dims else "Standard"
                            st.caption(f"Type: **{item.get('format_label', 'IMAGE')} Image** | Resolution: **{dim_str}** | Size: **{format_size(item['size_bytes'])}**")
                    else:
                        st.error(f"⚠️ Inspection Error: {item['error']}")
                with col_up:
                    if st.button("⬆️ Up", key=f"btn_up_{idx}", disabled=(idx == 0), use_container_width=True):
                        queue[idx], queue[idx - 1] = queue[idx - 1], queue[idx]
                        st.rerun()
                with col_dn:
                    if st.button("⬇️ Down", key=f"btn_down_{idx}", disabled=(idx == len(queue) - 1), use_container_width=True):
                        queue[idx], queue[idx + 1] = queue[idx + 1], queue[idx]
                        st.rerun()
                with col_rm:
                    if st.button("❌ Remove", key=f"btn_del_{idx}", use_container_width=True):
                        removed = queue.pop(idx)
                        st.session_state.joiner_seen_uids.discard(removed["uid"])
                        st.session_state.joiner_result = None
                        st.rerun()

        ba1, ba2, _ = st.columns([2, 2, 4])
        with ba1:
            if st.button("Reverse Order", use_container_width=True):
                queue.reverse()
                st.rerun()
        with ba2:
            if st.button("🗑️ Clear Entire Queue", use_container_width=True):
                st.session_state.joiner_queue = []
                st.session_state.joiner_seen_uids.clear()
                st.session_state.joiner_result = None
                st.rerun()

        st.markdown("---")
        st.subheader("Extraction & Export Settings")
        with st.container(border=True):
            s1, s2 = st.columns(2)
            with s1:
                export_format_choice = st.selectbox(
                    "🎯 Choose Extraction / Output Format:",
                    options=[
                        "📄 Consolidated PDF Document (.pdf)",
                        "🖼️ High-Res Image Package (.zip of PNGs)",
                        "🖼️ Compressed Image Package (.zip of JPEGs)",
                        "📑 Multi-Page TIFF Document (.tiff)"
                    ],
                    index=0
                )
                fmt_code = "PDF"
                if "PNG" in export_format_choice:
                    fmt_code = "PNG_ZIP"
                elif "JPEG" in export_format_choice:
                    fmt_code = "JPEG_ZIP"
                elif "TIFF" in export_format_choice:
                    fmt_code = "TIFF"

                output_base_name = st.text_input("Base Output Filename", value="synthesized_document")

            with s2:
                if fmt_code == "PDF":
                    add_toc_bookmarks = st.checkbox("📑 Generate Table of Contents (Outline Bookmarks)", value=True)
                    selected_dpi = 150
                else:
                    add_toc_bookmarks = False
                    selected_dpi = st.select_slider("Image Rendering Resolution (DPI)", options=[100, 150, 200, 300], value=150)

        if len(queue) < 2:
            st.warning("⚠️ At least **2 files** (PDFs or Images) are required in the queue to perform a join.")
        else:
            if st.button("Join & Extract Files Now", type="primary", use_container_width=True):
                try:
                    with st.spinner(f"Joining {len(queue)} files and compiling into {fmt_code}..."):
                        merge_res = merge_files(
                            items=queue,
                            output_filename=output_base_name,
                            output_format=fmt_code,
                            add_bookmarks=add_toc_bookmarks,
                            render_dpi=selected_dpi
                        )
                        st.session_state.joiner_result = merge_res
                    st.success(f"🎉 Successfully joined {merge_res['total_files']} files ({merge_res['total_pages']} pages)!")
                except Exception as e:
                    st.error(f"Join & extraction failed: {e}")

        if st.session_state.joiner_result is not None:
            res = st.session_state.joiner_result
            st.markdown("---")
            st.subheader(f"Synthesized Output Ready ({res['format']})")
            with st.container(border=True):
                r1, r2, r3, r4 = st.columns(4)
                with r1:
                    st.metric("Files Merged", f"{res['total_files']} items")
                with r2:
                    st.metric("Total Synthesized Pages", f"{res['total_pages']} pages")
                with r3:
                    st.metric("Output File Size", format_size(res["total_size_bytes"]))
                with r4:
                    st.metric("Format", res["format"])

                with st.expander("📑 View Document Sequence Matrix", expanded=True):
                    for item in res["file_breakdown"]:
                        b_col1, b_col2, b_col3 = st.columns([1, 6, 3])
                        with b_col1:
                            st.write(f"**#{item['order']}**")
                        with b_col2:
                            t_badge = "📄 PDF" if item["file_type"] == "PDF" else "🖼️ Image"
                            st.write(f"{item['filename']} `({t_badge})`")
                        with b_col3:
                            st.write(f"Pages **{item['start_page']}** – **{item['end_page']}** ({item['pages']} page{'s' if item['pages']>1 else ''})")

                st.download_button(
                    label=f"⬇️ Download {res['output_filename']} ({format_size(res['total_size_bytes'])})",
                    data=res["bytes"],
                    file_name=res["output_filename"],
                    mime=res["mime_type"],
                    type="primary",
                    use_container_width=True
                )
                if res["format"] != "PDF" and "pdf_bytes" in res:
                    st.download_button(
                        label=f"📄 Also Download as Single Consolidated PDF ({format_size(len(res['pdf_bytes']))})",
                        data=res["pdf_bytes"],
                        file_name=f"{os.path.splitext(res['output_filename'])[0]}.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )


# ==============================================================================
# TOOL 2: ✂️ PAGESLICER (PDF PAGE SPLITTER & EXTRACTOR)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_SPLITTER:
    st.header("PageSlicer · Page Splitter & Range Extractor")
    st.markdown("Divide multi-page PDFs into single-page files (individual or ZIP) or extract specific page ranges.")

    uploaded_pdf = st.file_uploader("Upload PDF Document", type=["pdf"], key="direct_pdf_uploader")

    if uploaded_pdf is not None:
        pdf_bytes = uploaded_pdf.read()
        pdf_name = os.path.splitext(uploaded_pdf.name)[0]

        try:
            total_pages = get_pdf_page_count(pdf_bytes)
            with st.container(border=True):
                m1, m2 = st.columns(2)
                m1.metric("📁 Uploaded File", uploaded_pdf.name)
                m2.metric("📄 Total Page Count", f"{total_pages} pages")

            operation = st.radio(
                "Choose Splitting Action:",
                ["Divide PDF into Single Pages", "Extract Specific Page Range (From Page X to Y)"],
                horizontal=True
            )

            if operation == "Divide PDF into Single Pages":
                st.subheader("1. Single Page Splitter")
                st.write(f"Split **{total_pages}-page** PDF into **{total_pages} individual single-page PDF documents**.")

                if st.button("Split PDF into Single Pages", type="primary", use_container_width=True):
                    with st.spinner("Splitting PDF pages..."):
                        split_res = split_pdf_to_single_pages(pdf_bytes, base_filename=pdf_name)
                    st.success(f"Successfully divided into {total_pages} single-page PDFs!")

                    st.download_button(
                        label=f"📦 Download All Single Pages as ZIP ({split_res['zip_filename']})",
                        data=split_res["zip_bytes"],
                        file_name=split_res["zip_filename"],
                        mime="application/zip",
                        use_container_width=True
                    )

                    st.markdown("##### Download Individual Pages")
                    page_cols = st.columns(min(3, total_pages))
                    for idx, page_info in enumerate(split_res["single_pages"]):
                        col_target = page_cols[idx % len(page_cols)]
                        with col_target:
                            st.download_button(
                                label=f"📄 Page {page_info['page_number']}",
                                data=page_info["bytes"],
                                file_name=page_info["filename"],
                                mime="application/pdf",
                                use_container_width=True,
                                key=f"btn_page_{page_info['page_number']}"
                            )

            elif operation == "Extract Specific Page Range (From Page X to Y)":
                st.subheader("2. Page Range Extractor")
                col_from, col_to = st.columns(2)
                with col_from:
                    from_page = st.number_input("From Page (Start)", min_value=1, max_value=total_pages, value=1, step=1)
                with col_to:
                    to_page = st.number_input("To Page (End)", min_value=1, max_value=total_pages, value=total_pages, step=1)

                if from_page > to_page:
                    st.error("⚠️ Invalid range: 'From Page' must be less than or equal to 'To Page'.")
                else:
                    selected_count = to_page - from_page + 1
                    st.info(f"Extracting **{selected_count} page(s)** (Page {from_page} through Page {to_page} of {total_pages} total).")

                    if st.button(f"Extract Pages {from_page} to {to_page}", type="primary", use_container_width=True):
                        with st.spinner(f"Extracting pages {from_page} to {to_page}..."):
                            ext_res = extract_pdf_pages(pdf_bytes, start_page=from_page, end_page=to_page, base_filename=pdf_name)
                        st.success(f"Successfully extracted {selected_count} page(s)!")

                        st.download_button(
                            label=f"⬇️ Download Extracted PDF ({ext_res['filename']})",
                            data=ext_res["pdf_bytes"],
                            file_name=ext_res["filename"],
                            mime="application/pdf",
                            use_container_width=True
                        )

        except Exception as e:
            st.error(f"Failed to process PDF: {e}")


# ==============================================================================
# TOOL 3: 🔄 PAGEFORGE (ROTATE, REORDER & NUMBER)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_ORGANIZER:
    st.header("PageForge · Page Geometry & Organization")
    st.markdown("Rotate upside-down pages, customize reading sequences, delete unwanted sheets, or stamp clean page numbers.")

    up_organizer_pdf = st.file_uploader("Upload PDF Document to Organize", type=["pdf"], key="forge_uploader")

    if up_organizer_pdf:
        org_bytes = up_organizer_pdf.read()
        base_name = os.path.splitext(up_organizer_pdf.name)[0]
        total_p = get_pdf_page_count(org_bytes)

        with st.container(border=True):
            m1, m2, m3 = st.columns(3)
            m1.metric("📁 Document", up_organizer_pdf.name)
            m2.metric("📄 Total Pages", f"{total_p} page(s)")
            m3.metric("📦 Size", format_size(len(org_bytes)))

        tab_rot, tab_reord, tab_nums = st.tabs(["🔄 Rotate Pages", "🔀 Reorder & Delete", "🔢 Dynamic Page Numbering"])

        # Tab 1: Rotate Pages
        with tab_rot:
            st.subheader("Rotate Pages")
            st.caption("Fix scanned or rotated pages by rotating 90°, 180°, or 270°.")

            col_deg, col_target = st.columns(2)
            with col_deg:
                rot_choice = st.selectbox(
                    "Rotation Direction & Angle:",
                    ["90° Clockwise ↷", "180° Upside Down ↻", "90° Counter-Clockwise ↶ (270°)"]
                )
                angle_deg = 90
                if "180" in rot_choice:
                    angle_deg = 180
                elif "Counter-Clockwise" in rot_choice:
                    angle_deg = 270

            with col_target:
                target_mode = st.selectbox(
                    "Apply Rotation To:",
                    ["All Pages", "Odd Pages Only (1, 3, 5...)", "Even Pages Only (2, 4, 6...)", "Custom Pages Selection"]
                )

            custom_pages = ""
            if "Custom" in target_mode:
                custom_pages = st.text_input("Enter Page Numbers to Rotate (e.g., 1, 3-5):", value="1")

            mode_key = "all"
            if "Odd" in target_mode:
                mode_key = "odd"
            elif "Even" in target_mode:
                mode_key = "even"
            elif "Custom" in target_mode:
                mode_key = "custom"

            if st.button("Apply Page Rotation", type="primary", use_container_width=True):
                try:
                    with st.spinner("Rotating pages..."):
                        rotated_bytes = rotate_pdf_pages(org_bytes, angle_deg, target_mode=mode_key, custom_pages_str=custom_pages)
                    st.success("Pages rotated successfully!")
                    st.download_button(
                        "⬇️ Download Rotated PDF",
                        data=rotated_bytes,
                        file_name=f"{base_name}_rotated.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True
                    )
                except Exception as e:
                    st.error(f"Rotation failed: {e}")

        # Tab 2: Reorder & Delete Pages
        with tab_reord:
            st.subheader("Reorder & Delete Pages")
            st.caption("Specify new reading order or discard blank and unwanted pages.")

            ord_in = st.text_input(
                "New Page Order (leave blank to keep current order):",
                placeholder=f"e.g., 1, 3, 2, 4-{total_p}",
                help="Specify the exact page order. Ranges like 4-7 are fully supported."
            )
            del_in = st.text_input(
                "Pages to Delete / Discard (optional):",
                placeholder="e.g., 2, 5",
                help="Any page numbers listed here will be removed from the final output."
            )
            rev_flag = st.checkbox("🔄 Reverse Document (flip entire page order)", value=False)

            if st.button("Reorder & Clean Document", type="primary", use_container_width=True):
                try:
                    with st.spinner("Processing page order..."):
                        reordered_bytes = reorder_and_delete_pages(
                            org_bytes,
                            order_str=ord_in,
                            delete_pages_str=del_in,
                            reverse_order=rev_flag
                        )
                    new_p_count = get_pdf_page_count(reordered_bytes)
                    st.success(f"Document successfully reorganized! Output has {new_p_count} page(s).")
                    st.download_button(
                        f"⬇️ Download Reordered PDF ({new_p_count} pages)",
                        data=reordered_bytes,
                        file_name=f"{base_name}_reordered.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True
                    )
                except Exception as e:
                    st.error(f"Reordering failed: {e}")

        # Tab 3: Dynamic Page Numbering
        with tab_nums:
            st.subheader("Dynamic Page Numbering & Headers")
            st.caption("Stamp elegant page numbers across all pages.")

            col_fmt, col_pos = st.columns(2)
            with col_fmt:
                template_choice = st.selectbox(
                    "Numbering Format Template:",
                    [
                        "Page {page} of {total}",
                        "- {page} -",
                        "{page} / {total}",
                        "Page {page}",
                        "Custom Template"
                    ]
                )
                if template_choice == "Custom Template":
                    custom_template = st.text_input("Enter Template (use {page} and {total}):", value="Doc • Page {page}")
                else:
                    custom_template = template_choice

            with col_pos:
                pos_choice = st.selectbox(
                    "Stamp Placement Position:",
                    [
                        "Bottom Center (Standard Footer)",
                        "Bottom Right",
                        "Bottom Left",
                        "Top Center (Standard Header)",
                        "Top Right",
                        "Top Left"
                    ]
                )
                pos_map = {
                    "Bottom Center (Standard Footer)": "bottom_center",
                    "Bottom Right": "bottom_right",
                    "Bottom Left": "bottom_left",
                    "Top Center (Standard Header)": "top_center",
                    "Top Right": "top_right",
                    "Top Left": "top_left"
                }
                pos_code = pos_map.get(pos_choice, "bottom_center")

            c_fsize, c_margin = st.columns(2)
            with c_fsize:
                font_sz = st.slider("Font Size (Points):", min_value=8, max_value=18, value=10)
            with c_margin:
                margin_pt = st.slider("Page Margin (Points):", min_value=15, max_value=60, value=30)

            if st.button("Stamp Page Numbers Now", type="primary", use_container_width=True):
                try:
                    with st.spinner("Stamping page numbers..."):
                        numbered_bytes = add_page_numbers(
                            org_bytes,
                            format_template=custom_template,
                            position=pos_code,
                            font_size=font_sz,
                            margin_pts=float(margin_pt)
                        )
                    st.success("Page numbers stamped successfully!")
                    st.download_button(
                        "⬇️ Download Numbered PDF",
                        data=numbered_bytes,
                        file_name=f"{base_name}_numbered.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True
                    )
                except Exception as e:
                    st.error(f"Failed to add page numbers: {e}")


# ==============================================================================
# TOOL 4: 🔐 GUARDPDF (PROTECT, WATERMARK & SCRUB)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_SECURITY:
    st.header("GuardPDF · Security, Watermark & Privacy")
    st.markdown("Password protect, decrypt, apply text/logo watermarks, and scrub identifying metadata from documents.")

    sec_file = st.file_uploader("Upload PDF Document to Secure", type=["pdf"], key="guard_uploader")

    if sec_file:
        sec_bytes = sec_file.read()
        base_name = os.path.splitext(sec_file.name)[0]

        try:
            meta_info = get_pdf_metadata(sec_bytes)
            with st.container(border=True):
                m1, m2, m3 = st.columns(3)
                m1.metric("📁 Document", sec_file.name)
                m2.metric("📄 Pages", f"{meta_info['page_count']} page(s)")
                m3.metric("🔒 Encryption Status", "Encrypted 🔒" if meta_info["is_encrypted"] else "Unencrypted 🔓")

            sec_tab1, sec_tab2, sec_tab3, sec_tab4 = st.tabs([
                "🔒 Password Protect",
                "🔓 Decrypt / Unlock",
                "💧 Watermark Overlay",
                "🛡️ Metadata & Privacy"
            ])

            # Tab 1: Password Protect
            with sec_tab1:
                st.subheader("Encrypt PDF with Password")
                st.caption("Set a user password to lock viewing and configure fine-grained permissions.")

                col_pw1, col_pw2 = st.columns(2)
                with col_pw1:
                    u_pwd = st.text_input("User Password (Required to Open):", type="password", key="sec_u_pwd")
                with col_pw2:
                    o_pwd = st.text_input("Owner Password (Optional, for admin permissions):", type="password", key="sec_o_pwd")

                col_p1, col_p2 = st.columns(2)
                with col_p1:
                    perm_print = st.checkbox("Allow Document Printing", value=True)
                with col_p2:
                    perm_copy = st.checkbox("Allow Text & Content Copying", value=True)

                if st.button("🔒 Encrypt Document Now", type="primary", use_container_width=True):
                    if not u_pwd:
                        st.warning("Please enter a User Password to protect the document.")
                    else:
                        try:
                            with st.spinner("Encrypting PDF with 128-bit AES..."):
                                enc_bytes = encrypt_pdf(
                                    sec_bytes,
                                    user_password=u_pwd,
                                    owner_password=o_pwd if o_pwd else None,
                                    allow_printing=perm_print,
                                    allow_copying=perm_copy
                                )
                            st.success("PDF protected successfully!")
                            st.download_button(
                                "⬇️ Download Protected PDF",
                                data=enc_bytes,
                                file_name=f"{base_name}_protected.pdf",
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True
                            )
                        except Exception as e:
                            st.error(f"Encryption failed: {e}")

            # Tab 2: Unlock / Decrypt
            with sec_tab2:
                st.subheader("Remove Password Protection")
                st.caption("Unlock a password-protected PDF to generate an open, unencrypted copy.")

                unlock_pwd = st.text_input("Enter Document Password to Unlock:", type="password", key="sec_unlock_pwd")
                if st.button("🔓 Decrypt & Remove Password", type="primary", use_container_width=True):
                    if not unlock_pwd:
                        st.warning("Please enter the password to unlock this file.")
                    else:
                        try:
                            with st.spinner("Decrypting PDF..."):
                                dec_bytes = decrypt_pdf(sec_bytes, password=unlock_pwd)
                            st.success("Document successfully unlocked!")
                            st.download_button(
                                "⬇️ Download Unlocked PDF",
                                data=dec_bytes,
                                file_name=f"{base_name}_unlocked.pdf",
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True
                            )
                        except Exception as e:
                            st.error(f"Decryption failed: {e}")

            # Tab 3: Watermark Overlay
            with sec_tab3:
                st.subheader("Apply Custom Watermark")
                st.caption("Stamp confidential notices or company logos across all pages.")

                wm_mode = st.radio("Watermark Type:", ["Text Watermark", "Image / Logo Watermark"], horizontal=True)

                if wm_mode == "Text Watermark":
                    col_t1, col_t2 = st.columns(2)
                    with col_t1:
                        wm_text = st.text_input("Watermark Text:", value="CONFIDENTIAL")
                        wm_angle = st.slider("Rotation Angle (°):", min_value=-90, max_value=90, value=45)
                    with col_t2:
                        wm_pos = st.selectbox("Placement Position:", ["Center Diagonal (Standard)", "Header", "Footer", "Tiled Repeating Matrix"])
                        wm_pos_map = {
                            "Center Diagonal (Standard)": "center",
                            "Header": "header",
                            "Footer": "footer",
                            "Tiled Repeating Matrix": "tile"
                        }
                        pos_code = wm_pos_map.get(wm_pos, "center")
                        wm_font_sz = st.slider("Font Size:", min_value=16, max_value=72, value=40)

                    c_opac, c_col = st.columns(2)
                    with c_opac:
                        wm_opacity = st.slider("Opacity / Transparency:", min_value=0.05, max_value=1.0, value=0.25, step=0.05)
                    with c_col:
                        wm_color_choice = st.selectbox("Text Color:", ["Muted Gray", "Crimson Red", "Royal Blue", "Forest Green"])
                        color_map = {
                            "Muted Gray": (0.5, 0.5, 0.5),
                            "Crimson Red": (0.85, 0.1, 0.1),
                            "Royal Blue": (0.1, 0.3, 0.85),
                            "Forest Green": (0.1, 0.6, 0.2)
                        }
                        chosen_rgb = color_map.get(wm_color_choice, (0.5, 0.5, 0.5))

                    if st.button("Apply Text Watermark", type="primary", use_container_width=True):
                        try:
                            with st.spinner("Applying text watermark..."):
                                wm_bytes = watermark_pdf(
                                    sec_bytes,
                                    text=wm_text,
                                    opacity=wm_opacity,
                                    angle=wm_angle,
                                    font_size=wm_font_sz,
                                    color_rgb=chosen_rgb,
                                    position=pos_code
                                )
                            st.success("Watermark applied successfully!")
                            st.download_button(
                                "⬇️ Download Watermarked PDF",
                                data=wm_bytes,
                                file_name=f"{base_name}_watermarked.pdf",
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True
                            )
                        except Exception as e:
                            st.error(f"Watermarking failed: {e}")

                else:
                    up_logo = st.file_uploader("Upload Watermark Logo / Image (PNG / JPEG):", type=["png", "jpg", "jpeg"])
                    logo_opacity = st.slider("Logo Opacity:", min_value=0.05, max_value=1.0, value=0.3, step=0.05)
                    if up_logo and st.button("Apply Image Watermark", type="primary", use_container_width=True):
                        try:
                            with st.spinner("Overlaying watermark image..."):
                                wm_bytes = watermark_pdf(sec_bytes, image_bytes=up_logo.read(), opacity=logo_opacity)
                            st.success("Image watermark applied successfully!")
                            st.download_button(
                                "⬇️ Download Watermarked PDF",
                                data=wm_bytes,
                                file_name=f"{base_name}_watermarked.pdf",
                                mime="application/pdf",
                                type="primary",
                                use_container_width=True
                            )
                        except Exception as e:
                            st.error(f"Failed to apply logo watermark: {e}")

            # Tab 4: Metadata Inspector & Cleaner
            with sec_tab4:
                st.subheader("Metadata Inspector & Privacy Cleaner")
                st.caption("Inspect and update document properties or wipe all metadata to protect your privacy.")

                st.write("**Current Metadata Tags:**")
                st.json({k: v for k, v in meta_info.items() if k not in ["raw"]})

                col_cl1, col_cl2 = st.columns(2)
                with col_cl1:
                    new_title = st.text_input("Document Title:", value=meta_info.get("title", ""))
                    new_author = st.text_input("Author Name:", value=meta_info.get("author", ""))
                with col_cl2:
                    new_subject = st.text_input("Subject:", value=meta_info.get("subject", ""))
                    new_creator = st.text_input("Creator / Organization:", value=meta_info.get("creator", ""))

                btn_c1, btn_c2 = st.columns(2)
                with btn_c1:
                    if st.button("💾 Save Updated Metadata", use_container_width=True):
                        try:
                            up_bytes = update_pdf_metadata(sec_bytes, {
                                "title": new_title,
                                "author": new_author,
                                "subject": new_subject,
                                "creator": new_creator
                            })
                            st.success("Metadata updated successfully!")
                            st.download_button("⬇️ Download PDF with Updated Metadata", data=up_bytes, file_name=f"{base_name}_metadata.pdf", mime="application/pdf", use_container_width=True)
                        except Exception as e:
                            st.error(f"Failed to update metadata: {e}")

                with btn_c2:
                    if st.button("🛡️ Wipe All Metadata (Sanitize Privacy)", type="primary", use_container_width=True):
                        try:
                            scrub_bytes = strip_pdf_metadata(sec_bytes)
                            st.success("All identifying metadata stripped successfully!")
                            st.download_button("⬇️ Download Sanitized PDF", data=scrub_bytes, file_name=f"{base_name}_sanitized.pdf", mime="application/pdf", use_container_width=True)
                        except Exception as e:
                            st.error(f"Sanitization failed: {e}")

        except Exception as e:
            st.error(f"Error inspecting PDF security properties: {e}")


# ==============================================================================
# TOOL 5: 🖼️ PIXELRENDER (HIGH-RES PDF TO IMAGES)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_RASTER:
    st.header("PixelRender · High-Resolution PDF to Images")
    st.markdown("Convert every page of a PDF document into crystal-clear images with custom DPI resolutions.")

    rast_file = st.file_uploader("Upload PDF Document to Rasterize", type=["pdf"], key="raster_uploader")

    if rast_file:
        rast_bytes = rast_file.read()
        base_name = os.path.splitext(rast_file.name)[0]
        total_p = get_pdf_page_count(rast_bytes)

        with st.container(border=True):
            m1, m2 = st.columns(2)
            m1.metric("📁 Document", rast_file.name)
            m2.metric("📄 Total Pages to Render", f"{total_p} page(s)")

        with st.container(border=True):
            c_dpi, c_fmt, c_qual = st.columns(3)
            with c_dpi:
                dpi_preset = st.select_slider(
                    "Rendering Resolution (DPI):",
                    options=[72, 100, 150, 200, 300],
                    value=150,
                    help="72 DPI = fast/web, 150 DPI = standard screen, 300 DPI = crystal-clear print"
                )
            with c_fmt:
                target_format = st.selectbox(
                    "Image Format:",
                    ["PNG (Lossless Quality)", "JPEG (Optimized)", "WEBP (Modern & Small)", "TIFF (Archival)"]
                )
                fmt_code = "PNG"
                if "JPEG" in target_format:
                    fmt_code = "JPEG"
                elif "WEBP" in target_format:
                    fmt_code = "WEBP"
                elif "TIFF" in target_format:
                    fmt_code = "TIFF"

            with c_qual:
                if fmt_code in ["JPEG", "WEBP"]:
                    qual_slider = st.slider("Quality (%):", min_value=20, max_value=100, value=85)
                else:
                    qual_slider = 90
                    st.caption("Lossless encoding active.")

        if st.button("Render All Pages to Images", type="primary", use_container_width=True):
            try:
                with st.spinner(f"Rasterizing {total_p} pages at {dpi_preset} DPI into {fmt_code}..."):
                    raster_res = convert_pdf_to_images(
                        rast_bytes,
                        dpi=dpi_preset,
                        output_format=fmt_code,
                        jpeg_quality=qual_slider,
                        base_filename=base_name
                    )
                st.session_state.raster_result = raster_res
                st.success(f"🎉 Successfully rendered all {raster_res['total_pages']} pages!")
            except Exception as e:
                st.error(f"Rendering failed: {e}")

        if "raster_result" in st.session_state and st.session_state.raster_result:
            res = st.session_state.raster_result
            st.markdown("---")
            st.subheader("Rendered Image Gallery & Downloads")

            st.download_button(
                label=f"⬇️ Download All {res['total_pages']} Pages as ZIP ({format_size(res['zip_size_bytes'])})",
                data=res["zip_bytes"],
                file_name=res["zip_filename"],
                mime="application/zip",
                type="primary",
                use_container_width=True
            )

            st.markdown("##### Page Gallery & Individual Downloads")
            gal_cols = st.columns(min(3, res["total_pages"]))
            for idx, p_info in enumerate(res["pages"]):
                col_tgt = gal_cols[idx % len(gal_cols)]
                with col_tgt:
                    with st.container(border=True):
                        st.image(p_info["pil_image"], caption=f"Page {p_info['page_number']} ({p_info['width']}x{p_info['height']} px)")
                        st.download_button(
                            label=f"⬇️ Page {p_info['page_number']}",
                            data=p_info["bytes"],
                            file_name=p_info["filename"],
                            mime=p_info["mime_type"],
                            use_container_width=True,
                            key=f"btn_rast_dl_{p_info['page_number']}"
                        )


# ==============================================================================
# TOOL 5B: PIXELSCALE (IMAGE RESIZER — EXACT W x H PIXELS)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_IMG_RESIZE:
    st.header("PixelScale · Image resizer (exact pixels)")
    st.markdown(
        "Resize any image to exact pixel dimensions (for example **3000 × 3000 px**) with "
        "pad, center-crop, stretch, or aspect-preserving fit modes."
    )

    up_img = st.file_uploader(
        "Upload image file",
        type=SUPPORTED_IMAGE_EXTENSIONS,
        key="px_scale_uploader",
        help="Supports PNG, JPEG, WEBP, BMP, and TIFF.",
    )

    if up_img is None:
        st.session_state.px_scale_sig = None
        st.session_state.px_scale_info = None
        st.session_state.px_scale_result = None
        st.session_state.px_scale_jpeg_result = None
        st.info("Upload an image above to set target pixel dimensions (e.g. 3000 × 3000 px).", icon=":material/photo_size_select_large:")
    else:
        img_bytes = up_img.getvalue()
        base_name = os.path.splitext(up_img.name)[0]
        file_sig = f"{up_img.name}_{len(img_bytes)}"

        if file_sig != st.session_state.px_scale_sig:
            st.session_state.px_scale_sig = file_sig
            st.session_state.px_scale_result = None
            st.session_state.px_scale_jpeg_result = None
            try:
                img_info = inspect_image_bytes(img_bytes)
                st.session_state.px_scale_info = img_info
                st.session_state.px_scale_w = img_info["width"]
                st.session_state.px_scale_h = img_info["height"]
            except Exception as exc:
                st.session_state.px_scale_info = None
                st.error(f"Could not read image: {exc}")

        info = st.session_state.px_scale_info
        if info:
            orig_w, orig_h = info["width"], info["height"]
            with st.container(border=True):
                sm1, sm2, sm3, sm4 = st.columns(4)
                sm1.metric("Source file", up_img.name)
                sm2.metric("Original size", f"{orig_w:,} × {orig_h:,} px")
                sm3.metric("File size", format_size(info["size_bytes"]))
                dpi_str = f" · {info['dpi'][0]} DPI" if info.get("dpi") else ""
                sm4.metric("Format", f"{info['format']}{dpi_str}")

            def _apply_preset(pw: int, ph: int):
                st.session_state.px_scale_w = pw
                st.session_state.px_scale_h = ph

            def _swap_dims():
                st.session_state.px_scale_w, st.session_state.px_scale_h = (
                    st.session_state.px_scale_h,
                    st.session_state.px_scale_w,
                )

            def _sync_h_from_w():
                if st.session_state.get("px_scale_lock") and orig_w > 0:
                    new_h = round(st.session_state.px_scale_w * orig_h / orig_w)
                    st.session_state.px_scale_h = max(1, min(MAX_DIMENSION_PX, int(new_h)))

            def _sync_w_from_h():
                if st.session_state.get("px_scale_lock") and orig_h > 0:
                    new_w = round(st.session_state.px_scale_h * orig_w / orig_h)
                    st.session_state.px_scale_w = max(1, min(MAX_DIMENSION_PX, int(new_w)))

            with st.container(border=True):
                st.subheader("Target dimensions & mode")
                st.caption("Quick presets:")
                preset_cols = st.columns(len(IMG_SIZE_PRESETS))
                for idx, (label, pw, ph) in enumerate(IMG_SIZE_PRESETS):
                    with preset_cols[idx]:
                        st.button(
                            label.split(" ")[0] + " × " + label.split(" ")[2],
                            key=f"px_preset_{pw}x{ph}",
                            help=label,
                            width="stretch",
                            on_click=_apply_preset,
                            args=(pw, ph),
                        )

                dc1, dc2, dc3 = st.columns([2, 2, 1])
                with dc1:
                    target_w = st.number_input(
                        "Width (px)",
                        min_value=1,
                        max_value=MAX_DIMENSION_PX,
                        step=10,
                        key="px_scale_w",
                        on_change=_sync_h_from_w,
                    )
                with dc2:
                    target_h = st.number_input(
                        "Height (px)",
                        min_value=1,
                        max_value=MAX_DIMENSION_PX,
                        step=10,
                        key="px_scale_h",
                        on_change=_sync_w_from_h,
                    )
                with dc3:
                    st.write("")
                    st.button(
                        "Swap",
                        icon=":material/swap_horiz:",
                        width="stretch",
                        key="px_scale_swap",
                        help="Swap width and height",
                        on_click=_swap_dims,
                    )

                st.checkbox(
                    "Lock original aspect ratio when typing",
                    key="px_scale_lock",
                    help=f"Locks width and height to {orig_w}:{orig_h} while editing dimensions.",
                )

                mode_options = [
                    ("pad", "Fit & pad (exact W × H, no crop)"),
                    ("crop", "Fill & center crop (exact W × H)"),
                    ("exact", "Stretch exact (W × H)"),
                    ("contain", "Fit inside (keep aspect, no pad)"),
                ]
                mode_labels = {k: v for k, v in mode_options}
                resize_mode = st.selectbox(
                    "Resize mode",
                    options=[k for k, _ in mode_options],
                    index=0,
                    format_func=lambda k: mode_labels[k],
                    key="px_scale_mode",
                )

                oc1, oc2, oc3 = st.columns(3)
                with oc1:
                    fmt_choice = st.selectbox(
                        "Output format",
                        options=["Keep original"] + list(IMG_OUTPUT_FORMATS.keys()),
                        index=0,
                        key="px_scale_fmt",
                    )
                    effective_fmt = info["format"] if fmt_choice == "Keep original" else fmt_choice
                with oc2:
                    resample_choice = st.selectbox(
                        "Resampling filter",
                        options=list(IMG_RESAMPLING_FILTERS.keys()),
                        index=0,
                        key="px_scale_resample",
                        help="LANCZOS gives the sharpest result for photos and 3000 × 3000 exports. NEAREST preserves hard edges for pixel art.",
                    )
                with oc3:
                    dpi_choice = st.selectbox(
                        "DPI metadata",
                        options=[None, 72, 150, 300],
                        index=0,
                        format_func=lambda v: "Keep default" if v is None else f"{v} DPI",
                        key="px_scale_dpi",
                    )

                supports_alpha = effective_fmt in ("PNG", "WEBP", "TIFF")
                bg_hex = "#FFFFFF"
                transparent_pad = False
                if resize_mode == "pad" or (info["has_alpha"] and not supports_alpha):
                    pc1, pc2 = st.columns([1, 2])
                    with pc1:
                        bg_hex = st.color_picker("Background / pad color", value="#FFFFFF", key="px_scale_bg")
                    with pc2:
                        if resize_mode == "pad" and supports_alpha:
                            transparent_pad = st.checkbox(
                                "Use transparent padding instead of solid color",
                                value=info["has_alpha"],
                                key="px_scale_trans_pad",
                            )
                        elif resize_mode == "pad":
                            st.caption(f"{effective_fmt} does not support transparency; solid background color will be used.")

                img_quality = 92
                if effective_fmt in ("JPEG", "WEBP"):
                    img_quality = st.slider(
                        f"{effective_fmt} quality (%)",
                        min_value=10,
                        max_value=100,
                        value=92,
                        key="px_scale_quality",
                    )

                target_ext = IMG_OUTPUT_FORMATS[effective_fmt]["ext"]
                default_out_name = f"{base_name}_{int(target_w)}x{int(target_h)}"
                out_name_raw = st.text_input(
                    "Output file name",
                    value=default_out_name,
                    key=f"px_scale_outname_{file_sig}_{int(target_w)}x{int(target_h)}",
                )
                effective_out_name = sanitize_image_filename(
                    out_name_raw, target_ext=target_ext, default_name=default_out_name
                )
                st.caption(f"Output file: `{effective_out_name}`")

            action_label = (
                f"Resize image (fit inside {int(target_w):,} × {int(target_h):,} px)"
                if resize_mode == "contain"
                else f"Resize image to {int(target_w):,} × {int(target_h):,} px"
            )
            act_c1, act_c2 = st.columns([2, 1])
            with act_c2:
                if effective_fmt != "JPEG":
                    also_jpeg = st.checkbox(
                        "Also export as JPEG?",
                        value=False,
                        key="px_scale_also_jpeg",
                        help="Generate a matching .jpg copy alongside your resized image.",
                    )
                    if also_jpeg:
                        jpeg_side_quality = st.slider(
                            "JPEG copy quality (%)",
                            min_value=10,
                            max_value=100,
                            value=img_quality if effective_fmt == "WEBP" else 92,
                            key="px_scale_jpeg_side_quality",
                        )
                    else:
                        jpeg_side_quality = 92
                else:
                    also_jpeg = False
                    jpeg_side_quality = img_quality
                    st.caption("Output is already JPEG.")
            with act_c1:
                run_resize = st.button(
                    action_label,
                    type="primary",
                    icon=":material/photo_size_select_large:",
                    width="stretch",
                    key="px_scale_run_btn",
                )

            if run_resize:
                try:
                    with st.spinner(f"Resizing image to {int(target_w):,} × {int(target_h):,} px..."):
                        res = resize_image_bytes(
                            image_bytes=img_bytes,
                            filename=up_img.name,
                            width=int(target_w),
                            height=int(target_h),
                            mode=resize_mode,
                            output_format=effective_fmt,
                            resampling=resample_choice,
                            quality=img_quality,
                            dpi=dpi_choice,
                            background_hex=bg_hex,
                            transparent_padding=transparent_pad,
                            output_filename=effective_out_name,
                        )
                        jpeg_res = None
                        if also_jpeg and effective_fmt != "JPEG":
                            jpeg_out_name = sanitize_image_filename(
                                out_name_raw, target_ext="jpg", default_name=default_out_name
                            )
                            jpeg_res = resize_image_bytes(
                                image_bytes=img_bytes,
                                filename=up_img.name,
                                width=int(target_w),
                                height=int(target_h),
                                mode=resize_mode,
                                output_format="JPEG",
                                resampling=resample_choice,
                                quality=jpeg_side_quality,
                                dpi=dpi_choice,
                                background_hex=bg_hex,
                                transparent_padding=False,
                                output_filename=jpeg_out_name,
                            )
                    st.session_state.px_scale_result = res
                    st.session_state.px_scale_jpeg_result = jpeg_res
                    if jpeg_res:
                        st.success(
                            f"Resized to **{res['width']:,} × {res['height']:,} px** — "
                            f"{res['format']} ({format_size(res['size_bytes'])}) + JPEG ({format_size(jpeg_res['size_bytes'])})"
                        )
                    else:
                        st.success(f"Resized to **{res['width']:,} × {res['height']:,} px** ({format_size(res['size_bytes'])})")
                except Exception as exc:
                    st.error(f"Resize failed: {exc}")

            if st.session_state.px_scale_result:
                res = st.session_state.px_scale_result
                jpeg_res = st.session_state.px_scale_jpeg_result
                st.markdown("---")
                st.subheader("Resized image preview & download")

                with st.container(border=True):
                    rm1, rm2, rm3, rm4 = st.columns(4)
                    rm1.metric("Output pixels", f"{res['width']:,} × {res['height']:,} px")
                    rm2.metric("Output size", format_size(res["size_bytes"]))
                    rm3.metric("Format", f"{res['format']}" + (f" · {res['dpi']} DPI" if res.get("dpi") else ""))
                    scale_x = res["width"] / res["orig_width"] if res["orig_width"] else 1.0
                    scale_y = res["height"] / res["orig_height"] if res["orig_height"] else 1.0
                    scale_str = f"{scale_x:.2f}×" if abs(scale_x - scale_y) < 0.01 else f"{scale_x:.2f}× / {scale_y:.2f}×"
                    rm4.metric("Scale factor", scale_str)

                    pv1, pv2 = st.columns(2)
                    with pv1:
                        st.image(img_bytes, caption=f"Original ({res['orig_width']:,} × {res['orig_height']:,} px)", width="stretch")
                    with pv2:
                        st.image(res["image_bytes"], caption=f"Resized ({res['width']:,} × {res['height']:,} px)", width="stretch")

                    if res["format"] != "JPEG":
                        dl_c1, dl_c2 = st.columns([2, 1])
                        with dl_c1:
                            st.download_button(
                                label=f"Download {res['output_filename']} ({res['width']:,} × {res['height']:,} px · {format_size(res['size_bytes'])})",
                                data=res["image_bytes"],
                                file_name=res["output_filename"],
                                mime=res["mime_type"],
                                type="primary",
                                icon=":material/download:",
                                width="stretch",
                                key="px_scale_download_btn",
                            )
                        with dl_c2:
                            if jpeg_res:
                                st.download_button(
                                    label=f"Download JPEG ({format_size(jpeg_res['size_bytes'])})",
                                    data=jpeg_res["image_bytes"],
                                    file_name=jpeg_res["output_filename"],
                                    mime="image/jpeg",
                                    type="secondary",
                                    icon=":material/download:",
                                    width="stretch",
                                    key="px_scale_download_jpeg_btn",
                                )
                            else:
                                if st.button(
                                    "Need JPEG too?",
                                    type="secondary",
                                    icon=":material/image:",
                                    width="stretch",
                                    key="px_scale_make_jpeg_btn",
                                    help="Generate a matching JPEG copy at the same pixel dimensions.",
                                ):
                                    try:
                                        with st.spinner("Creating JPEG copy..."):
                                            jpeg_out_name = sanitize_image_filename(
                                                os.path.splitext(res["output_filename"])[0],
                                                target_ext="jpg",
                                                default_name=default_out_name,
                                            )
                                            st.session_state.px_scale_jpeg_result = resize_image_bytes(
                                                image_bytes=img_bytes,
                                                filename=up_img.name,
                                                width=res["width"],
                                                height=res["height"],
                                                mode=res["mode"],
                                                output_format="JPEG",
                                                resampling=res["resampling"],
                                                quality=jpeg_side_quality,
                                                dpi=res.get("dpi"),
                                                background_hex=bg_hex,
                                                transparent_padding=False,
                                                output_filename=jpeg_out_name,
                                            )
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(f"JPEG export failed: {exc}")
                    else:
                        st.download_button(
                            label=f"Download {res['output_filename']} ({res['width']:,} × {res['height']:,} px · {format_size(res['size_bytes'])})",
                            data=res["image_bytes"],
                            file_name=res["output_filename"],
                            mime=res["mime_type"],
                            type="primary",
                            icon=":material/download:",
                            width="stretch",
                            key="px_scale_download_btn",
                        )


# ==============================================================================
# TOOL 6: ⚖️ DIFFVISION (VISUAL PDF COMPARATOR)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_DIFF:
    st.header("DiffVision · Visual PDF Comparator")
    st.markdown("Compare two PDF versions side-by-side: detect changes, shifted equations, and layout edits with pixel-level precision.")

    col_up_a, col_up_b = st.columns(2)
    with col_up_a:
        st.markdown("##### 📄 Document A (Original / Version 1)")
        doc_a_file = st.file_uploader("Upload Version 1 (A)", type=["pdf"], key="diff_uploader_a")
    with col_up_b:
        st.markdown("##### 📄 Document B (Modified / Version 2)")
        doc_b_file = st.file_uploader("Upload Version 2 (B)", type=["pdf"], key="diff_uploader_b")

    if doc_a_file and doc_b_file:
        bytes_a = doc_a_file.read()
        bytes_b = doc_b_file.read()

        pages_a = get_pdf_page_count(bytes_a)
        pages_b = get_pdf_page_count(bytes_b)

        with st.container(border=True):
            m1, m2, m3 = st.columns(3)
            m1.metric("Doc A Pages", f"{pages_a} pages")
            m2.metric("Doc B Pages", f"{pages_b} pages")
            diff_pages = abs(pages_a - pages_b)
            m3.metric("Page Count Delta", f"{diff_pages} page{'s' if diff_pages!=1 else ''}")

        col_sens, col_res = st.columns(2)
        with col_sens:
            diff_sens = st.slider("Difference Sensitivity Threshold:", min_value=10, max_value=60, value=25, help="Lower = more sensitive to subtle font/rendering changes.")
        with col_res:
            diff_dpi = st.select_slider("Comparison Resolution (DPI):", options=[100, 150, 200], value=150)

        if st.button("Run Visual Comparison Now", type="primary", use_container_width=True):
            try:
                with st.spinner("Analyzing document differences across pages..."):
                    diff_res = compare_pdfs(bytes_a, bytes_b, dpi=diff_dpi, threshold=diff_sens)
                st.session_state.diff_result = diff_res
                st.success(f"Comparison finished! Overall Document Similarity: **{diff_res['overall_similarity']}%**")
            except Exception as e:
                st.error(f"Comparison failed: {e}")

        if "diff_result" in st.session_state and st.session_state.diff_result:
            res = st.session_state.diff_result
            st.markdown("---")
            st.subheader("Visual Diff Results & Inspection")

            with st.container(border=True):
                r1, r2, r3 = st.columns(3)
                r1.metric("Overall Visual Match", f"{res['overall_similarity']}%")
                r2.metric("Visual Change", f"{round(100.0 - res['overall_similarity'], 2)}%")
                r3.metric("Pages Inspected", f"{res['total_compared_pages']} page(s)")

            st.download_button(
                label="⬇️ Download Visual Diff Inspection Report (ZIP of all pages)",
                data=res["zip_bytes"],
                file_name=res["zip_filename"],
                mime="application/zip",
                type="primary",
                use_container_width=True
            )

            st.markdown("##### 👁️ Page-by-Page Comparison [Doc A | Visual Diff Overlay | Doc B]")
            st.caption("Differences are highlighted in **vibrant magenta / red**.")

            for p in res["pages"]:
                with st.expander(f"Page {p['page_number']} — Similarity: {p['similarity_pct']}% ({p['changed_pixels']} differing pixels)", expanded=(p['similarity_pct'] < 99.5)):
                    st.image(p["composite_image"], caption=f"Left: Doc A (v1) | Center: Visual Diff Highlight | Right: Doc B (v2)", use_container_width=True)


# ==============================================================================
# TOOL 7: 🔍 TEXTSCOPE (OCR & TEXT EXTRACTION)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_EXTRACTOR:
    st.header("TextScope · Text, Table & OCR Extraction")
    st.markdown("Extract raw text, analyze reading telemetry, or run OCR on scanned documents; export to Markdown and TXT.")

    ocr_ready, ocr_msg = check_ocr_availability()

    extr_file = st.file_uploader("Upload PDF Document to Extract Text", type=["pdf"], key="extractor_uploader")

    if extr_file:
        extr_bytes = extr_file.read()
        base_name = os.path.splitext(extr_file.name)[0]
        total_p = get_pdf_page_count(extr_bytes)

        with st.container(border=True):
            m1, m2 = st.columns(2)
            m1.metric("📁 Document", extr_file.name)
            m2.metric("📄 Total Pages", f"{total_p} page(s)")

        strategy = st.radio(
            "Extraction Engine:",
            ["⚡ Digital Text Extraction (pypdf - Fast, native text)", "👁️ Optical Character Recognition (OCR - For scanned pages)"],
            horizontal=True
        )

        if "OCR" in strategy and not ocr_ready:
            st.warning(f"⚠️ {ocr_msg} Using digital extraction is recommended unless Tesseract OCR binary is installed.")

        if st.button("Extract Text Now", type="primary", use_container_width=True):
            try:
                with st.spinner("Extracting text and telemetry..."):
                    if "OCR" in strategy and ocr_ready:
                        text_res = extract_ocr_text(extr_bytes)
                    else:
                        text_res = extract_native_text(extr_bytes)
                st.session_state.extractor_result = text_res
                st.success("Text extracted successfully!")
            except Exception as e:
                st.error(f"Extraction failed: {e}")

        if "extractor_result" in st.session_state and st.session_state.extractor_result:
            res = st.session_state.extractor_result
            st.markdown("---")
            st.subheader("Document Telemetry")

            with st.container(border=True):
                t1, t2, t3, t4 = st.columns(4)
                t1.metric("Total Word Count", f"{res['total_words']:,} words")
                t2.metric("Total Characters", f"{res['total_chars']:,} chars")
                t3.metric("Est. Reading Time", f"~{res['reading_time_mins']} min(s)")
                t4.metric("Blank Pages", f"{res['empty_pages_count']} page(s)")

            dl_c1, dl_c2 = st.columns(2)
            with dl_c1:
                st.download_button(
                    "⬇️ Download as Formatted Markdown (.md)",
                    data=res["markdown"],
                    file_name=f"{base_name}_extracted.md",
                    mime="text/markdown",
                    type="primary",
                    use_container_width=True
                )
            with dl_c2:
                st.download_button(
                    "⬇️ Download as Plain Text (.txt)",
                    data=res["plain_text"],
                    file_name=f"{base_name}_extracted.txt",
                    mime="text/plain",
                    use_container_width=True
                )

            st.markdown("##### Preview Extracted Document Text")
            st.text_area("Document Content", value=res["plain_text"], height=320)


# ==============================================================================
# TOOL 8: 🎧 AUDIODOC (PDF VOICE & NARRATION READER)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_AUDIO:
    st.header("AudioDoc · PDF Voice Narration")
    st.markdown("Convert research papers, articles, and textbooks into spoken audiobooks. Listen live or download MP3 files.")

    audio_file = st.file_uploader("Upload PDF Document to Narrate", type=["pdf"], key="audio_uploader")

    if audio_file:
        audio_bytes = audio_file.read()
        base_name = os.path.splitext(audio_file.name)[0]
        total_p = get_pdf_page_count(audio_bytes)

        with st.container(border=True):
            m1, m2 = st.columns(2)
            m1.metric("📁 Document", audio_file.name)
            m2.metric("📄 Total Pages", f"{total_p} page(s)")

        col_sp, col_ep = st.columns(2)
        with col_sp:
            sp_val = st.number_input("Start From Page:", min_value=1, max_value=total_p, value=1)
        with col_ep:
            ep_val = st.number_input("End At Page:", min_value=1, max_value=total_p, value=min(total_p, 5))

        col_lang, col_speed = st.columns(2)
        with col_lang:
            accent_choice = st.selectbox(
                "Voice Accent & Locale:",
                ["US English (com)", "British English (co.uk)", "Australian English (com.au)", "Indian English (co.in)"]
            )
            tld_map = {
                "US English (com)": "com",
                "British English (co.uk)": "co.uk",
                "Australian English (com.au)": "com.au",
                "Indian English (co.in)": "co.in"
            }
            chosen_tld = tld_map.get(accent_choice, "com")
        with col_speed:
            slow_flag = st.checkbox("Slower Speaking Pace", value=False)

        if st.button("🎙️ Generate Spoken Narration (MP3)", type="primary", use_container_width=True):
            if not GTTS_AVAILABLE:
                st.error("gTTS library is not installed. Please install gTTS.")
            else:
                try:
                    with st.spinner("Extracting text and synthesizing speech..."):
                        speech_text_info = extract_text_for_speech(audio_bytes, start_page=sp_val, end_page=ep_val)
                        if not speech_text_info["text"]:
                            st.warning("No readable text found on the selected pages.")
                        else:
                            audio_res = generate_speech_audio(speech_text_info["text"], lang="en", tld=chosen_tld, slow=slow_flag)
                            audio_res["text_info"] = speech_text_info
                            st.session_state.audio_result = audio_res
                            st.success("🎉 Audiobook Narration Generated Successfully!")
                except Exception as e:
                    st.error(f"Speech synthesis failed: {e}")

        if "audio_result" in st.session_state and st.session_state.audio_result:
            res = st.session_state.audio_result
            txt_info = res["text_info"]
            st.markdown("---")
            st.subheader("Listen to Audio Narration")

            with st.container(border=True):
                m1, m2, m3 = st.columns(3)
                m1.metric("Pages Read", f"Pages {txt_info['start_page']}–{txt_info['end_page']}")
                m2.metric("Spoken Words", f"{txt_info['total_words']} words")
                m3.metric("Est. Duration", f"~{txt_info['est_duration_mins']} mins")

            # In-app audio player
            st.audio(res["audio_bytes"], format="audio/mp3")

            st.download_button(
                label=f"⬇️ Download Audiobook MP3 ({format_size(res['size_bytes'])})",
                data=res["audio_bytes"],
                file_name=f"{base_name}_narration.mp3",
                mime="audio/mp3",
                type="primary",
                use_container_width=True
            )

            with st.expander("Show Spoken Narration Transcript"):
                st.write(txt_info["text"])


# ==============================================================================
# TOOL 8B: VIDEOMP3 (VIDEO TO AUDIO MP3 CONVERTER)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_VIDEO_AUDIO:
    st.header("VideoMP3 · Video to audio converter (MP3 / WAV / FLAC)")
    st.markdown(
        "Extract clean audio tracks from local video files (MP4, MOV, MKV, AVI, WEBM, and more) "
        "into MP3 — or open the lossless dialog to export **WAV** or **FLAC** — with trimming, loudness normalization, and tags."
    )

    ffmpeg_ready, ffmpeg_status = check_ffmpeg_availability()
    if ffmpeg_ready:
        st.caption(f":material/check_circle: {ffmpeg_status} · Processing runs 100% locally.")
    else:
        st.error(ffmpeg_status)

    uploaded_video = st.file_uploader(
        "Upload video file",
        type=SUPPORTED_VIDEO_EXTENSIONS,
        key="video_mp3_uploader",
        help="Supported formats: MP4, MOV, MKV, AVI, WEBM, FLV, WMV, M4V, 3GP, MPEG, MPG, TS, OGV (up to 500 MB).",
    )

    if uploaded_video is None:
        st.session_state.video_audio_sig = None
        st.session_state.video_audio_probe = None
        st.session_state.video_audio_probe_error = None
        st.session_state.video_audio_result = None
        st.info("Upload a video file above to inspect its audio stream and convert it to MP3.", icon=":material/movie:")
    else:
        video_bytes = uploaded_video.getvalue()
        base_name = os.path.splitext(uploaded_video.name)[0]
        file_sig = f"{uploaded_video.name}_{len(video_bytes)}"

        if file_sig != st.session_state.video_audio_sig:
            st.session_state.video_audio_sig = file_sig
            st.session_state.video_audio_result = None
            st.session_state.video_audio_probe = None
            st.session_state.video_audio_probe_error = None
            if ffmpeg_ready:
                try:
                    with st.spinner("Inspecting video streams..."):
                        st.session_state.video_audio_probe = probe_video_bytes(
                            video_bytes, filename=uploaded_video.name
                        )
                except Exception as exc:
                    st.session_state.video_audio_probe_error = str(exc)

        probe_info = st.session_state.video_audio_probe
        probe_error = st.session_state.video_audio_probe_error

        with st.container(border=True):
            vm1, vm2, vm3, vm4 = st.columns(4)
            vm1.metric("Source file", uploaded_video.name)
            vm2.metric("Video size", format_size(len(video_bytes)))
            duration_label = (
                format_timestamp(probe_info.get("duration_seconds"))
                if probe_info and probe_info.get("duration_seconds") is not None
                else "Unknown"
            )
            vm3.metric("Duration", duration_label)
            if probe_info and probe_info.get("has_audio"):
                sr_val = probe_info.get("audio_sample_rate")
                sr_str = f"{sr_val:,} Hz" if sr_val else "Unknown rate"
                vm4.metric("Audio stream", f"{(probe_info.get('audio_codec') or 'audio').upper()} · {sr_str}")
            elif probe_info:
                vm4.metric("Audio stream", "None detected")
            else:
                vm4.metric("Audio stream", "Unavailable")

            if probe_info:
                meta_bits = []
                if probe_info.get("video_codec"):
                    meta_bits.append(f"Video: {probe_info['video_codec'].upper()}")
                if probe_info.get("resolution"):
                    meta_bits.append(f"Resolution: {probe_info['resolution']}")
                if probe_info.get("audio_channels"):
                    meta_bits.append(f"Channels: {probe_info['audio_channels']}")
                if probe_info.get("bitrate_kbps"):
                    meta_bits.append(f"Total bitrate: {probe_info['bitrate_kbps']} kbps")
                if meta_bits:
                    st.caption(" · ".join(meta_bits))

            if st.checkbox("Preview source video", value=False, key="vid_mp3_preview_src"):
                st.video(video_bytes)

        if probe_error:
            st.error(f"Could not inspect video metadata: {probe_error}")
        elif probe_info and not probe_info.get("has_audio"):
            st.warning("This video does not contain an audio track to extract.", icon=":material/volume_off:")

        has_valid_audio = bool(ffmpeg_ready and probe_info and probe_info.get("has_audio"))

        with st.container(border=True):
            st.subheader("Audio output settings")

            fn_col, ext_col = st.columns([4, 1])
            with fn_col:
                out_name_raw = st.text_input(
                    "Output file name",
                    value=f"{base_name}_audio",
                    key=f"vid_mp3_outname_{file_sig}",
                )
            with ext_col:
                st.text_input(
                    "Format",
                    value=".mp3",
                    disabled=True,
                    key="vid_mp3_ext_display",
                )

            effective_mp3_name = sanitize_mp3_filename(out_name_raw, default_name=f"{base_name}_audio")
            st.caption(f"Output file: `{effective_mp3_name}`")

            opt_c1, opt_c2, opt_c3 = st.columns(3)
            with opt_c1:
                selected_bitrate = st.select_slider(
                    "MP3 bitrate (kbps)",
                    options=BITRATE_OPTIONS,
                    value=192,
                    key="vid_mp3_bitrate",
                    help="128 kbps works well for speech, 192 kbps is balanced, 320 kbps is maximum MP3 quality.",
                )
            with opt_c2:
                selected_sr = st.selectbox(
                    "Sample rate",
                    options=[None] + SAMPLE_RATE_OPTIONS,
                    index=2,
                    format_func=lambda v: "Keep original" if v is None else f"{v:,} Hz",
                    key="vid_mp3_samplerate",
                )
            with opt_c3:
                channel_label = st.segmented_control(
                    "Channels",
                    options=["Stereo", "Mono", "Original"],
                    default="Stereo",
                    key="vid_mp3_channels",
                )
                channel_map = {"Stereo": 2, "Mono": 1, "Original": None}
                selected_channels = channel_map.get(channel_label, 2)

            src_duration = probe_info.get("duration_seconds") if probe_info else None
            normalize_flag = st.checkbox(
                "Normalize loudness (EBU R128)",
                value=False,
                key="vid_mp3_normalize",
                help="Balances quiet and loud speech or music sections using FFmpeg loudnorm.",
            )
            trim_enabled = st.checkbox(
                "Trim audio segment (start and end time)",
                value=False,
                key="vid_mp3_trim_enabled",
            )

            start_sec = None
            end_sec = None
            trim_valid = True
            if trim_enabled:
                tc1, tc2 = st.columns(2)
                with tc1:
                    start_str = st.text_input(
                        "Start time (MM:SS or HH:MM:SS)",
                        value="00:00",
                        key=f"vid_mp3_start_{file_sig}",
                    )
                with tc2:
                    default_end = format_timestamp(src_duration) if src_duration is not None else ""
                    end_str = st.text_input(
                        "End time (optional, MM:SS or HH:MM:SS)",
                        value=default_end,
                        key=f"vid_mp3_end_{file_sig}",
                    )
                try:
                    start_sec = parse_timestamp(start_str) if start_str.strip() else 0.0
                    end_sec = parse_timestamp(end_str) if end_str.strip() else None
                    if end_sec is not None and end_sec <= start_sec:
                        st.error("End time must be greater than start time.")
                        trim_valid = False
                    elif src_duration is not None and start_sec >= src_duration:
                        st.error(f"Start time must be earlier than {format_timestamp(src_duration)}.")
                        trim_valid = False
                except ValueError as exc:
                    st.error(str(exc))
                    trim_valid = False

            with st.expander("Optional MP3 ID3 tags", expanded=False):
                tag_c1, tag_c2, tag_c3 = st.columns(3)
                with tag_c1:
                    id3_title = st.text_input("Title", value=base_name, key=f"vid_mp3_title_{file_sig}")
                with tag_c2:
                    id3_artist = st.text_input("Artist", value="", key=f"vid_mp3_artist_{file_sig}")
                with tag_c3:
                    id3_album = st.text_input("Album", value="", key=f"vid_mp3_album_{file_sig}")

        act_col1, act_col2 = st.columns([2, 1])
        with act_col1:
            if st.button(
                "Extract audio to MP3",
                type="primary",
                icon=":material/graphic_eq:",
                width="stretch",
                disabled=not (has_valid_audio and trim_valid),
                key="vid_mp3_extract_btn",
            ):
                try:
                    with st.spinner(f"Extracting MP3 audio at {selected_bitrate} kbps..."):
                        conv_res = convert_video_to_mp3(
                            video_bytes=video_bytes,
                            filename=uploaded_video.name,
                            output_filename=effective_mp3_name,
                            bitrate_kbps=selected_bitrate,
                            sample_rate=selected_sr,
                            channels=selected_channels,
                            start_time=start_sec if trim_enabled else None,
                            end_time=end_sec if trim_enabled else None,
                            normalize_volume=normalize_flag,
                            id3_title=id3_title or None,
                            id3_artist=id3_artist or None,
                            id3_album=id3_album or None,
                        )
                    st.session_state.video_audio_result = conv_res
                    st.success(f"MP3 ready: `{conv_res['output_filename']}` ({format_size(conv_res['size_bytes'])})")
                except Exception as exc:
                    st.error(f"Video to MP3 conversion failed: {exc}")
        with act_col2:
            if st.button(
                "Convert to WAV or FLAC...",
                type="secondary",
                icon=":material/audio_file:",
                width="stretch",
                disabled=not (has_valid_audio and trim_valid),
                key="vid_mp3_open_lossless_btn",
            ):
                open_lossless_export_dialog(
                    video_bytes=video_bytes,
                    source_filename=uploaded_video.name,
                    default_base_name=out_name_raw or f"{base_name}_audio",
                    sample_rate=selected_sr,
                    channels=selected_channels,
                    start_time=start_sec if trim_enabled else None,
                    end_time=end_sec if trim_enabled else None,
                    normalize_volume=normalize_flag,
                    id3_title=id3_title or None,
                    id3_artist=id3_artist or None,
                    id3_album=id3_album or None,
                )

        if st.session_state.video_audio_result:
            res = st.session_state.video_audio_result
            fmt_label = res.get("format_label", "MP3")
            mime_type = res.get("mime_type", "audio/mpeg")
            st.markdown("---")
            st.subheader(f"Extracted {fmt_label} preview & download")

            with st.container(border=True):
                rm1, rm2, rm3, rm4 = st.columns(4)
                rm1.metric(f"{fmt_label} size", format_size(res["size_bytes"]))
                rm2.metric(
                    "Duration",
                    format_timestamp(res.get("duration_seconds"))
                    if res.get("duration_seconds") is not None
                    else "Unknown",
                )
                rm3.metric(
                    "Encoding",
                    res.get("quality_summary", f"{res['bitrate_kbps']} kbps"),
                )
                delta_str = (
                    f"-{res['reduction_percent']:.1f}% vs video"
                    if res["reduction_percent"] >= 0
                    else f"+{abs(res['reduction_percent']):.1f}% vs video"
                )
                rm4.metric("Size change", delta_str)

                st.audio(res["audio_bytes"], format=mime_type)

                dl_col, conv_col = st.columns([2, 1])
                with dl_col:
                    st.download_button(
                        label=f"Download {res['output_filename']} ({format_size(res['size_bytes'])})",
                        data=res["audio_bytes"],
                        file_name=res["output_filename"],
                        mime=mime_type,
                        type="primary",
                        icon=":material/download:",
                        width="stretch",
                        key="vid_audio_download_btn",
                    )
                with conv_col:
                    if st.button(
                        "Also convert to WAV / FLAC...",
                        type="secondary",
                        icon=":material/audio_file:",
                        width="stretch",
                        disabled=not (has_valid_audio and trim_valid),
                        key="vid_audio_reexport_lossless_btn",
                    ):
                        open_lossless_export_dialog(
                            video_bytes=video_bytes,
                            source_filename=uploaded_video.name,
                            default_base_name=out_name_raw or f"{base_name}_audio",
                            sample_rate=selected_sr,
                            channels=selected_channels,
                            start_time=start_sec if trim_enabled else None,
                            end_time=end_sec if trim_enabled else None,
                            normalize_volume=normalize_flag,
                            id3_title=id3_title or None,
                            id3_artist=id3_artist or None,
                            id3_album=id3_album or None,
                        )


# ==============================================================================
# TOOL 8C: AUDIOPAD (EXTEND SONG WITH SILENCE AT THE END)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_AUDIO_EXTEND:
    st.header("AudioPad · Extend song with silence")
    st.markdown(
        "Increase the total length of any song or audio clip by appending clean blank silence at the end. "
        "Pick an exact target duration or specify how much silence to add."
    )

    ffmpeg_ready, ffmpeg_status = check_ffmpeg_availability()
    if ffmpeg_ready:
        st.caption(f":material/check_circle: {ffmpeg_status} · Processing runs 100% locally.")
    else:
        st.error(ffmpeg_status)

    up_song = st.file_uploader(
        "Upload song or audio file",
        type=SUPPORTED_AUDIO_INPUT_EXTENSIONS,
        key="audiopad_uploader",
        help="Supports MP3, WAV, FLAC, M4A, AAC, OGG, OPUS, and WMA.",
    )

    if up_song is None:
        st.session_state.audiopad_sig = None
        st.session_state.audiopad_probe = None
        st.session_state.audiopad_probe_error = None
        st.session_state.audiopad_result = None
        st.info("Upload an audio track above to extend its length with blank silence at the end.", icon=":material/music_note:")
    else:
        song_bytes = up_song.getvalue()
        base_name = os.path.splitext(up_song.name)[0]
        src_ext = os.path.splitext(up_song.name)[1].lower().lstrip(".") or "mp3"
        default_fmt = normalize_audio_format(src_ext)
        file_sig = f"{up_song.name}_{len(song_bytes)}"

        if file_sig != st.session_state.audiopad_sig:
            st.session_state.audiopad_sig = file_sig
            st.session_state.audiopad_result = None
            st.session_state.audiopad_probe = None
            st.session_state.audiopad_probe_error = None
            if ffmpeg_ready:
                try:
                    with st.spinner("Inspecting audio track..."):
                        info = probe_audio_bytes(song_bytes, filename=up_song.name)
                    st.session_state.audiopad_probe = info
                    src_d = info.get("duration_seconds")
                    if src_d and src_d > 0:
                        st.session_state.audiopad_target_str = format_timestamp(src_d + 60.0)
                        st.session_state.audiopad_extra_str = "00:30"
                except Exception as exc:
                    st.session_state.audiopad_probe_error = str(exc)

        probe_info = st.session_state.audiopad_probe
        probe_error = st.session_state.audiopad_probe_error
        src_dur = probe_info.get("duration_seconds") if probe_info else None

        with st.container(border=True):
            am1, am2, am3, am4 = st.columns(4)
            am1.metric("Source file", up_song.name)
            am2.metric("Original length", format_timestamp(src_dur) if src_dur is not None else "Unknown")
            am3.metric("File size", format_size(len(song_bytes)))
            sr_val = probe_info.get("audio_sample_rate") if probe_info else None
            am4.metric("Format", f"{src_ext.upper()}" + (f" · {sr_val:,} Hz" if sr_val else ""))

            if st.checkbox("Preview original track", value=False, key="audiopad_preview_src"):
                st.audio(song_bytes, format=AUDIO_OUTPUT_META[default_fmt]["mime"])

        if probe_error:
            st.error(f"Could not inspect audio file: {probe_error}")
        elif probe_info and not probe_info.get("has_audio"):
            st.warning("No audio stream was found in this file.")

        can_extend = bool(ffmpeg_ready and probe_info and probe_info.get("has_audio") and src_dur and src_dur > 0)

        def _add_quick_silence(add_sec: float):
            if src_dur is not None:
                st.session_state.audiopad_target_str = format_timestamp(src_dur + add_sec)
            st.session_state.audiopad_extra_str = format_timestamp(add_sec)

        with st.container(border=True):
            st.subheader("Silence & duration settings")

            ext_mode = st.segmented_control(
                "How do you want to extend?",
                options=["Set target total length", "Add silence duration"],
                default="Set target total length",
                key="audiopad_mode",
            )
            use_target_mode = (ext_mode != "Add silence duration")

            st.caption("Quick silence presets:")
            qp_cols = st.columns(5)
            for idx, (qlabel, qsec) in enumerate([
                ("+15s", 15.0),
                ("+30s", 30.0),
                ("+1 min", 60.0),
                ("+2 min", 120.0),
                ("+5 min", 300.0),
            ]):
                with qp_cols[idx]:
                    st.button(
                        qlabel,
                        key=f"audiopad_quick_{int(qsec)}",
                        width="stretch",
                        on_click=_add_quick_silence,
                        args=(qsec,),
                    )

            extra_sec_arg = None
            target_sec_arg = None
            dur_valid = False
            preview_added = None
            preview_total = None

            if use_target_mode:
                target_str = st.text_input(
                    "Target total length (MM:SS or HH:MM:SS)",
                    key="audiopad_target_str",
                    help="Blank silence is added at the end until the song reaches this exact duration.",
                )
                try:
                    parsed_target = parse_timestamp(target_str)
                    if src_dur is not None and parsed_target <= src_dur:
                        st.error(
                            f"Target length ({format_timestamp(parsed_target)}) must be longer than "
                            f"the original track ({format_timestamp(src_dur)})."
                        )
                    else:
                        target_sec_arg = parsed_target
                        preview_total = parsed_target
                        preview_added = (parsed_target - src_dur) if src_dur is not None else None
                        dur_valid = True
                except ValueError as exc:
                    st.error(str(exc))
            else:
                extra_str = st.text_input(
                    "Blank silence to add at the end (MM:SS or HH:MM:SS)",
                    key="audiopad_extra_str",
                    help="Example: 00:30 adds 30 seconds, 02:00 adds 2 minutes.",
                )
                try:
                    parsed_extra = parse_timestamp(extra_str)
                    if parsed_extra <= 0:
                        st.error("Silence duration must be greater than 0 seconds.")
                    else:
                        extra_sec_arg = parsed_extra
                        preview_added = parsed_extra
                        preview_total = (src_dur + parsed_extra) if src_dur is not None else None
                        dur_valid = True
                except ValueError as exc:
                    st.error(str(exc))

            if dur_valid and src_dur is not None and preview_added is not None and preview_total is not None:
                st.info(
                    f"Original: **{format_timestamp(src_dur)}**  +  "
                    f"Blank silence: **{format_timestamp(preview_added)}**  =  "
                    f"Final length: **{format_timestamp(preview_total)}**",
                    icon=":material/schedule:",
                )

            fade_enabled = st.checkbox(
                "Add gentle fade-out before silence starts",
                value=False,
                key="audiopad_fade_enabled",
            )
            fade_sec = 0.0
            if fade_enabled:
                max_fade = float(min(15.0, max(1.0, src_dur or 5.0)))
                fade_sec = st.slider(
                    "Fade-out duration (seconds)",
                    min_value=0.5,
                    max_value=max_fade,
                    value=min(3.0, max_fade),
                    step=0.5,
                    key="audiopad_fade_sec",
                )

            oc1, oc2 = st.columns(2)
            with oc1:
                fmt_choice = st.selectbox(
                    "Output format",
                    options=["Keep original"] + [AUDIO_OUTPUT_META[k]["label"] for k in AUDIO_OUTPUT_META],
                    index=0,
                    key="audiopad_out_fmt",
                )
                effective_fmt = default_fmt if fmt_choice == "Keep original" else fmt_choice.lower()
            with oc2:
                ap_bitrate = 192
                ap_wav_depth = 16
                ap_flac_lvl = 5
                if effective_fmt in ("mp3", "m4a", "ogg"):
                    ap_bitrate = st.select_slider(
                        "Audio bitrate (kbps)",
                        options=BITRATE_OPTIONS,
                        value=192,
                        key="audiopad_bitrate",
                    )
                elif effective_fmt == "wav":
                    depth_lbl = st.segmented_control(
                        "WAV bit depth",
                        options=["16-bit PCM", "24-bit PCM"],
                        default="16-bit PCM",
                        key="audiopad_wav_depth",
                    )
                    ap_wav_depth = 24 if (depth_lbl and depth_lbl.startswith("24")) else 16
                elif effective_fmt == "flac":
                    ap_flac_lvl = st.slider(
                        "FLAC compression level",
                        min_value=0,
                        max_value=12,
                        value=5,
                        key="audiopad_flac_lvl",
                    )

            target_ext = AUDIO_OUTPUT_META[effective_fmt]["ext"]
            default_out = f"{base_name}_extended"
            raw_out_name = st.text_input(
                "Output file name",
                value=default_out,
                key=f"audiopad_outname_{file_sig}",
            )
            effective_out_name = sanitize_extended_filename(
                raw_out_name, target_ext=target_ext, default_name=default_out
            )
            st.caption(f"Output file: `{effective_out_name}`")

        btn_label = (
            f"Extend song to {format_timestamp(preview_total)}"
            if preview_total is not None
            else "Extend song with silence"
        )
        if st.button(
            btn_label,
            type="primary",
            icon=":material/more_time:",
            width="stretch",
            disabled=not (can_extend and dur_valid),
            key="audiopad_run_btn",
        ):
            try:
                with st.spinner("Appending silence and encoding audio..."):
                    ap_res = extend_audio_with_silence(
                        audio_bytes=song_bytes,
                        filename=up_song.name,
                        extra_seconds=extra_sec_arg,
                        target_total_seconds=target_sec_arg,
                        output_format=effective_fmt,
                        output_filename=effective_out_name,
                        bitrate_kbps=ap_bitrate,
                        wav_bit_depth=ap_wav_depth,
                        flac_compression_level=ap_flac_lvl,
                        fade_out_seconds=fade_sec,
                    )
                st.session_state.audiopad_result = ap_res
                st.success(
                    f"Extended to **{format_timestamp(ap_res['duration_seconds'])}** "
                    f"(+{format_timestamp(ap_res['added_silence_seconds'])} silence)"
                )
            except Exception as exc:
                st.error(f"Audio extension failed: {exc}")

        if st.session_state.audiopad_result:
            res = st.session_state.audiopad_result
            st.markdown("---")
            st.subheader(f"Extended {res['format_label']} preview & download")

            with st.container(border=True):
                rm1, rm2, rm3, rm4 = st.columns(4)
                rm1.metric("Original length", format_timestamp(res["orig_duration_seconds"]))
                rm2.metric("Silence added", f"+{format_timestamp(res['added_silence_seconds'])}")
                rm3.metric("Final length", format_timestamp(res["duration_seconds"]))
                rm4.metric("Output size", format_size(res["size_bytes"]))

                st.audio(res["audio_bytes"], format=res["mime_type"])

                st.download_button(
                    label=f"Download {res['output_filename']} ({format_timestamp(res['duration_seconds'])} · {format_size(res['size_bytes'])})",
                    data=res["audio_bytes"],
                    file_name=res["output_filename"],
                    mime=res["mime_type"],
                    type="primary",
                    icon=":material/download:",
                    width="stretch",
                    key="audiopad_download_btn",
                )


# ==============================================================================
# TOOL 8D: LINKAUDIO (PUBLIC NON-DRM URL TO MP3 / WAV / FLAC)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_URL_AUDIO:
    st.header("LinkAudio · Public URL to audio (MP3 / WAV / FLAC)")
    st.markdown(
        "Paste a direct public media URL (`.mp4`, `.mp3`, `.wav`, `.m4a`, `.webm`, etc.) or a public non-DRM "
        "video/audio page (such as your own uploads or Creative Commons content on YouTube, public websites, or public Instagram posts) "
        "to download and convert its audio locally."
    )
    st.info(
        "Use only with content you own or have permission to download. "
        "Spotify, Apple Music, and other DRM-protected, private, paywalled, or login/CAPTCHA-gated links are not supported.",
        icon=":material/info:",
    )

    ffmpeg_ready, ffmpeg_status = check_ffmpeg_availability()
    ytdlp_ready, ytdlp_status = check_ytdlp_availability()
    status_parts = [ffmpeg_status, ytdlp_status]
    if ffmpeg_ready and ytdlp_ready:
        st.caption(f":material/check_circle: {' · '.join(status_parts)}")
    else:
        if not ffmpeg_ready:
            st.error(ffmpeg_status)
        if not ytdlp_ready:
            st.warning(ytdlp_status)

    with st.container(border=True):
        url_input = st.text_input(
            "Public media or page URL",
            placeholder="https://example.com/lecture.mp4 or https://www.youtube.com/watch?v=...",
            key="link_audio_url_input",
        )

        # Inline live URL validation feedback for unsupported/DRM/invalid links
        url_error = None
        if url_input and url_input.strip():
            try:
                validate_media_url(url_input, resolve_dns=False)
            except ValueError as exc:
                url_error = str(exc)
                st.error(url_error)

        opt_c1, opt_c2, opt_c3 = st.columns(3)
        with opt_c1:
            la_fmt_label = st.segmented_control(
                "Output format",
                options=["MP3", "WAV", "FLAC"],
                default="MP3",
                key="link_audio_fmt",
            )
            la_fmt = (la_fmt_label or "MP3").lower()
        with opt_c2:
            la_sr = st.selectbox(
                "Sample rate",
                options=[None] + SAMPLE_RATE_OPTIONS,
                index=2,
                format_func=lambda v: "Keep original" if v is None else f"{v:,} Hz",
                key="link_audio_sr",
            )
        with opt_c3:
            la_ch_label = st.segmented_control(
                "Channels",
                options=["Stereo", "Mono", "Original"],
                default="Stereo",
                key="link_audio_ch",
            )
            la_channels = {"Stereo": 2, "Mono": 1, "Original": None}.get(la_ch_label, 2)

        la_bitrate = 192
        la_wav_depth = 16
        la_flac_lvl = 5
        if la_fmt == "mp3":
            la_bitrate = st.select_slider(
                "MP3 bitrate (kbps)",
                options=BITRATE_OPTIONS,
                value=192,
                key="link_audio_bitrate",
            )
        elif la_fmt == "wav":
            depth_lbl = st.segmented_control(
                "WAV bit depth",
                options=["16-bit PCM (CD quality)", "24-bit PCM (Studio)"],
                default="16-bit PCM (CD quality)",
                key="link_audio_wav_depth",
            )
            la_wav_depth = 24 if (depth_lbl and depth_lbl.startswith("24")) else 16
        else:
            la_flac_lvl = st.slider(
                "FLAC compression level",
                min_value=0,
                max_value=12,
                value=5,
                key="link_audio_flac_lvl",
            )

        la_normalize = st.checkbox(
            "Normalize loudness (EBU R128)",
            value=False,
            key="link_audio_normalize",
        )
        la_custom_name = st.text_input(
            "Output file name (optional — defaults to media title)",
            value="",
            placeholder="my_audio_track",
            key="link_audio_outname",
        )

    can_fetch = bool(ffmpeg_ready and url_input and url_input.strip() and not url_error)
    if st.button(
        f"Download & convert to {la_fmt.upper()}",
        type="primary",
        icon=":material/download:",
        width="stretch",
        disabled=not can_fetch,
        key="link_audio_run_btn",
    ):
        try:
            with st.spinner(f"Fetching public non-DRM media and encoding {la_fmt.upper()}..."):
                la_res = download_and_convert_url_to_audio(
                    url=url_input,
                    output_format=la_fmt,
                    output_filename=la_custom_name or None,
                    bitrate_kbps=la_bitrate,
                    sample_rate=la_sr,
                    channels=la_channels,
                    wav_bit_depth=la_wav_depth,
                    flac_compression_level=la_flac_lvl,
                    normalize_volume=la_normalize,
                )
            st.session_state.link_audio_result = la_res
            st.success(f"Ready: `{la_res['output_filename']}` ({format_size(la_res['size_bytes'])})")
        except Exception as exc:
            st.error(str(exc))

    if st.session_state.link_audio_result:
        res = st.session_state.link_audio_result
        st.markdown("---")
        st.subheader(f"Downloaded {res['format_label']} preview & download")

        with st.container(border=True):
            lm1, lm2, lm3, lm4 = st.columns(4)
            lm1.metric("Title", (res.get("title") or res["output_filename"])[:28])
            lm2.metric(
                "Duration",
                format_timestamp(res.get("duration_seconds"))
                if res.get("duration_seconds") is not None
                else "Unknown",
            )
            lm3.metric("Encoding", res.get("quality_summary", res["format_label"]))
            lm4.metric("File size", format_size(res["size_bytes"]))

            if res.get("uploader"):
                st.caption(f"Uploader: {res['uploader']} · Source method: `{res.get('source_kind', 'direct')}`")

            st.audio(res["audio_bytes"], format=res["mime_type"])

            st.download_button(
                label=f"Download {res['output_filename']} ({format_size(res['size_bytes'])})",
                data=res["audio_bytes"],
                file_name=res["output_filename"],
                mime=res["mime_type"],
                type="primary",
                icon=":material/download:",
                width="stretch",
                key="link_audio_download_btn",
            )


# ==============================================================================
# TOOL 9: 🗜️ OPTICOMPRESS (UNIVERSAL FILE COMPRESSOR)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_COMPRESSOR:
    st.header("OptiCompress · Lossless & Visual Compressor")
    st.markdown("Compress **PDFs, Images (JPEG, PNG, WEBP, TIFF, BMP)** to any target file size (KB / MB) or visual quality level.")

    uploaded_comp_file = st.file_uploader("Upload File to Compress (PDF, Image, Document)", key="universal_compressor_uploader")

    if uploaded_comp_file is not None:
        file_bytes = uploaded_comp_file.read()
        file_name = uploaded_comp_file.name
        orig_size_bytes = len(file_bytes)
        orig_size_kb = max(1.0, orig_size_bytes / 1024.0)
        orig_size_mb = orig_size_kb / 1024.0

        with st.container(border=True):
            info_col1, info_col2, info_col3 = st.columns(3)
            info_col1.metric("📁 Selected File", file_name)
            info_col2.metric("📦 Original Size", format_size(orig_size_bytes))
            file_ext = os.path.splitext(file_name)[1].upper().lstrip(".")
            info_col3.metric("🏷️ Detected Format", file_ext if file_ext else "UNKNOWN")

        st.markdown("---")
        st.subheader("Compression Settings & Controls")

        mode = st.radio("Select Compression Strategy:", ["Target Quality (%)", "Target File Size (KB / MB)"], horizontal=True, key="comp_mode_selector")

        target_quality = 65
        target_size_kb_arg = None

        if mode == "Target Quality (%)":
            st.markdown("##### Adjust Compression Quality")
            preset_cols = st.columns(4)
            with preset_cols[0]:
                if st.button("🔥 Extreme (20%)", use_container_width=True):
                    st.session_state["quality_slider_val"] = 20
                    st.session_state["quality_box_val"] = 20
            with preset_cols[1]:
                if st.button("Balanced (60%)", use_container_width=True):
                    st.session_state["quality_slider_val"] = 60
                    st.session_state["quality_box_val"] = 60
            with preset_cols[2]:
                if st.button("High Quality (85%)", use_container_width=True):
                    st.session_state["quality_slider_val"] = 85
                    st.session_state["quality_box_val"] = 85
            with preset_cols[3]:
                if st.button("Reset (65%)", use_container_width=True):
                    st.session_state["quality_slider_val"] = 65
                    st.session_state["quality_box_val"] = 65

            if "quality_slider_val" not in st.session_state:
                st.session_state["quality_slider_val"] = 65
            if "quality_box_val" not in st.session_state:
                st.session_state["quality_box_val"] = st.session_state["quality_slider_val"]

            def on_slider_change():
                st.session_state["quality_box_val"] = st.session_state["quality_slider_val"]
            def on_box_change():
                st.session_state["quality_slider_val"] = st.session_state["quality_box_val"]

            col_slider, col_box = st.columns([3, 1])
            with col_slider:
                st.slider("Quality Range Slider", min_value=5, max_value=95, step=1, key="quality_slider_val", on_change=on_slider_change)
            with col_box:
                st.number_input("Quality Value (%)", min_value=5, max_value=95, step=1, key="quality_box_val", on_change=on_box_change)

            target_quality = st.session_state["quality_slider_val"]

        else:
            st.markdown("##### Set Desired Target File Size")
            unit_col, _ = st.columns([1, 3])
            with unit_col:
                size_unit = st.radio("Size Unit", ["KB", "MB"], horizontal=True, key="size_unit_choice")

            max_limit = orig_size_mb if size_unit == "MB" else orig_size_kb
            min_limit = max(0.01, max_limit * 0.02)
            default_val = max(min_limit, min(max_limit * 0.5, max_limit - 0.01))

            target_slider_key = f"target_size_slider_{size_unit}"
            target_box_key = f"target_size_box_{size_unit}"

            if target_slider_key not in st.session_state:
                st.session_state[target_slider_key] = round(default_val, 2 if size_unit == "MB" else 0)
            if target_box_key not in st.session_state:
                st.session_state[target_box_key] = st.session_state[target_slider_key]

            def on_target_slider_change():
                st.session_state[target_box_key] = st.session_state[target_slider_key]
            def on_target_box_change():
                st.session_state[target_slider_key] = st.session_state[target_box_key]

            col_t_slider, col_t_box = st.columns([3, 1])
            with col_t_slider:
                step_val = 0.05 if size_unit == "MB" else 5.0
                st.slider(f"Target Size Range Slider ({size_unit})", min_value=float(round(min_limit, 2)), max_value=float(round(max_limit, 2)), step=float(step_val), key=target_slider_key, on_change=on_target_slider_change)
            with col_t_box:
                st.number_input(f"Target Size Box ({size_unit})", min_value=float(round(min_limit, 2)), max_value=float(round(max_limit, 2)), step=float(step_val), key=target_box_key, on_change=on_target_box_change)

            selected_target = st.session_state[target_slider_key]
            if size_unit == "MB":
                target_size_kb_arg = selected_target * 1024.0
            else:
                target_size_kb_arg = selected_target

            target_savings_est = max(0.0, (1.0 - (target_size_kb_arg / orig_size_kb)) * 100.0)
            st.info(f"🎯 Target: **{selected_target:.2f} {size_unit}** (Estimated reduction: ~**{target_savings_est:.1f}%**)")

        output_format_opt = None
        ext_lower = os.path.splitext(file_name)[1].lower()
        if ext_lower in [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"]:
            with st.expander("🖼️ Image Format Options (Optional)", expanded=False):
                format_choice = st.selectbox("Convert Image Format", ["Keep Original Format", "Convert to WebP (Smaller & Modern)", "Convert to JPEG (Broad Compatibility)"], index=0)
                if "WebP" in format_choice:
                    output_format_opt = "WEBP"
                elif "JPEG" in format_choice:
                    output_format_opt = "JPEG"

        st.markdown("---")
        if st.button("Compress File Now", type="primary", use_container_width=True):
            try:
                with st.spinner("Optimizing and compressing file..."):
                    comp_res = compress_file(file_source=file_bytes, filename=file_name, quality=target_quality, target_size_kb=target_size_kb_arg, output_format=output_format_opt)
                    st.session_state.compression_result = comp_res
                st.success("Compression Completed Successfully!")
            except Exception as e:
                st.error(f"Compression failed: {e}")

        if st.session_state.compression_result is not None:
            res = st.session_state.compression_result
            st.markdown("### 📊 Compression Results")
            with st.container(border=True):
                m_col1, m_col2, m_col3 = st.columns(3)
                m_col1.metric("Original Mass", format_size(res["original_size"]))
                m_col2.metric("Compressed Mass", format_size(res["compressed_size"]), delta=f"-{res['saved_percent']:.1f}%", delta_color="inverse")
                m_col3.metric("Total Space Saved", f"{format_size(res['saved_bytes'])} ({res['saved_percent']:.1f}%)")

            if res.get("file_type") == "image":
                with st.expander("👁️ Visual Comparison (Original vs Compressed)", expanded=True):
                    prev_c1, prev_c2 = st.columns(2)
                    with prev_c1:
                        st.markdown("**Original Image**")
                        st.image(file_bytes, use_container_width=True)
                    with prev_c2:
                        st.markdown("**Compressed Image**")
                        st.image(res["bytes"], use_container_width=True)

            st.download_button(
                label=f"⬇️ Download Compressed File ({res['output_filename']} - {format_size(res['compressed_size'])})",
                data=res["bytes"],
                file_name=res["output_filename"],
                mime=res["mime_type"],
                type="primary",
                use_container_width=True
            )


# ==============================================================================
# TOOL 10: 📝 TEXPUBLISH (LATEX DOCUMENTS & MATH STUDIO)
# ==============================================================================

elif st.session_state.current_tool == FEATURE_LATEX:
    st.header("TeXPublish · LaTeX Document & Equation Studio")
    st.markdown("Compile LaTeX documents into Word (`.docx`) & PDF, render math formulas into crisp 300 DPI PNGs, and validate BibTeX.")

    tex_tab1, tex_tab2, tex_tab3 = st.tabs([
        "📄 LaTeX to Word & PDF Converter",
        "🧮 Math Formula Studio & Renderer",
        "📚 BibTeX Citation Assistant"
    ])

    # Tab 1: Original LaTeX to DOCX & PDF
    with tex_tab1:
        st.subheader("LaTeX to Document Converter (DOCX & PDF)")
        input_method = st.radio("Choose Input Method:", ["Paste Text", "Upload File"], horizontal=True)

        latex_content = ""
        if input_method == "Paste Text":
            latex_content = st.text_area(
                "Paste LaTeX Source Code",
                height=260,
                placeholder=r"\documentclass{article}" + "\n" + r"\begin{document}" + "\n" + "Hello World!" + "\n" + r"\end{document}"
            )
        else:
            uploaded_file = st.file_uploader("Upload .tex Document", type=["tex"], key="tex_uploader")
            if uploaded_file:
                latex_content = uploaded_file.read().decode("utf-8")

        if latex_content:
            st.subheader("LaTeX Syntax Validation")
            with st.expander("Show Raw LaTeX Source Preview", expanded=False):
                st.code(latex_content, language="latex")

            errors = validate_latex(latex_content)
            if errors:
                st.error("Validation Errors Detected:")
                for error in errors:
                    st.write("•", error)
            else:
                st.success("No Validation Syntax Errors Found")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Generate DOCX Document", type="primary", use_container_width=True):
                if not latex_content.strip():
                    st.warning("Please enter or upload LaTeX content first.")
                else:
                    try:
                        with st.spinner("Transcribing LaTeX to DOCX..."):
                            docx_file = convert_latex_to_docx(latex_content)
                            st.session_state.docx_file = docx_file
                            st.session_state.pdf_file = None
                        st.success("DOCX Document Generated Successfully!")
                    except Exception as e:
                        st.error(f"Conversion Failed: {e}")

        if st.session_state.docx_file and os.path.exists(st.session_state.docx_file):
            st.markdown("---")
            with st.container(border=True):
                st.subheader("1. Download DOCX Document")
                with open(st.session_state.docx_file, "rb") as f:
                    st.download_button(
                        "⬇️ Download DOCX File",
                        data=f.read(),
                        file_name="converted.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True
                    )

                st.subheader("2. Optional PDF Export")
                if st.button("📄 Convert DOCX to PDF", use_container_width=True):
                    try:
                        with st.spinner("Converting DOCX to PDF..."):
                            pdf_file = convert_docx_to_pdf(st.session_state.docx_file)
                            st.session_state.pdf_file = pdf_file
                        st.success("PDF Document Generated Successfully!")
                    except Exception as e:
                        st.error(f"PDF Conversion Failed: {e}")

        if st.session_state.pdf_file and os.path.exists(st.session_state.pdf_file):
            st.markdown("---")
            with st.container(border=True):
                st.subheader("3. PDF Management & Page Slicing")
                with open(st.session_state.pdf_file, "rb") as f:
                    pdf_bytes = f.read()

                total_pages = get_pdf_page_count(pdf_bytes)
                st.info(f"📊 PDF Page Count: **{total_pages} page(s)**")
                st.download_button("⬇️ Download Full PDF Document", data=pdf_bytes, file_name="converted.pdf", mime="application/pdf", use_container_width=True)

    # Tab 2: Math Formula Studio
    with tex_tab2:
        st.subheader("Math Formula Studio & Image Renderer")
        st.caption("Write or select math formulas, preview them live, and export crisp 300 DPI PNGs for Word or PowerPoint.")

        st.markdown("##### 📚 Quick Insert Formula Templates")
        cat_choice = st.selectbox("Category:", list(FORMULA_CATALOG.keys()))
        selected_cat_formulas = FORMULA_CATALOG[cat_choice]
        f_name = st.selectbox("Select Formula Template:", list(selected_cat_formulas.keys()))
        sample_formula = selected_cat_formulas[f_name]

        eq_input = st.text_area(
            "LaTeX Mathematical Formula Code:",
            value=sample_formula,
            height=100,
            help="Type LaTeX math (e.g. \\int_{0}^{\\infty} e^{-x^2} dx = \\frac{\\sqrt{\\pi}}{2})"
        )

        st.markdown("##### 👁️ Live Formula Preview")
        try:
            st.latex(eq_input)
        except Exception as e:
            st.warning(f"Preview warning: {e}")

        col_opts1, col_opts2 = st.columns(2)
        with col_opts1:
            eq_fontsize = st.slider("Render Font Size:", min_value=16, max_value=48, value=26)
        with col_opts2:
            eq_trans = st.checkbox("Transparent Background (PNG)", value=True)

        if st.button("Render Formula as 300 DPI PNG", type="primary", use_container_width=True):
            if not MATPLOTLIB_AVAILABLE:
                st.error("matplotlib is required to render formula images.")
            else:
                try:
                    with st.spinner("Rendering equation..."):
                        img_bytes = render_latex_equation_image(
                            eq_input,
                            fontsize=eq_fontsize,
                            dpi=300,
                            transparent=eq_trans
                        )
                    st.session_state.formula_image_result = img_bytes
                    st.success("Equation rendered successfully!")
                except Exception as e:
                    st.error(f"Render failed: {e}")

        if "formula_image_result" in st.session_state and st.session_state.formula_image_result:
            st.image(st.session_state.formula_image_result, caption="Rendered Formula Preview (300 DPI)")
            st.download_button(
                "⬇️ Download Formula PNG Image (300 DPI)",
                data=st.session_state.formula_image_result,
                file_name="rendered_formula.png",
                mime="image/png",
                type="primary",
                use_container_width=True
            )

    # Tab 3: BibTeX Citation Assistant
    with tex_tab3:
        st.subheader("BibTeX Citation Formatter & Validator")
        st.caption("Validate citation entries, detect missing recommended fields, and beautify indentation.")

        sample_bib = """@article{einstein1905photoelectric,
  author = {Einstein, Albert},
  title = {Über einen die Erzeugung und Verwandlung des Lichtes betreffenden heuristischen Gesichtspunkt},
  journal = {Annalen der Physik},
  year = {1905},
  volume = {17},
  pages = {132--148}
}"""
        bib_input = st.text_area("Paste BibTeX Entry:", value=sample_bib, height=180)

        if st.button("Validate & Beautify BibTeX", type="primary", use_container_width=True):
            bib_res = validate_bibtex_entry(bib_input)
            if not bib_res["valid"]:
                st.error(f"⚠️ BibTeX Syntax Error: {bib_res['error']}")
            else:
                st.success(f"✅ Valid BibTeX `{bib_res['entry_type'].upper()}` entry (Key: `{bib_res['key']}`).")
                if bib_res["missing_recommended"]:
                    st.warning(f"Missing recommended standard fields: {', '.join(bib_res['missing_recommended'])}")

                st.markdown("##### Beautified BibTeX Code")
                st.code(bib_res["beautified"], language="bibtex")


# ==============================================================================
# TOOL 11: DOCCONVERT (UNIVERSAL PDF ⇄ WORD & PDF RENAMER)
# ==============================================================================

if st.session_state.current_tool == FEATURE_DOCMORPH:
    st.header("DocConvert · Universal Document Converter & Renamer")
    st.markdown(
        "Convert **PDF documents to editable Microsoft Word (`.docx`)**, **Word documents to PDF**, "
        "or **re-process & sanitize PDFs** with real-time **custom file renaming**."
    )

    conv_mode = st.radio(
        "Select Conversion Mode:",
        ["📄 PDF ➔ Word (.docx)", "📝 Word (.docx) ➔ PDF (Vice Versa)", "🛡️ Same PDF ➔ PDF (Sanitize & Standardize)"],
        horizontal=True
    )

    with st.container(border=True):
        if conv_mode == "📄 PDF ➔ Word (.docx)":
            target_ext = "docx"
            uploaded_file = st.file_uploader(
                "Upload PDF Document to Convert to Word (.docx):",
                type=["pdf"],
                key="conv_pdf_to_word_uploader"
            )
        elif conv_mode == "📝 Word (.docx) ➔ PDF (Vice Versa)":
            target_ext = "pdf"
            uploaded_file = st.file_uploader(
                "Upload Microsoft Word Document to Convert to PDF:",
                type=["docx", "doc"],
                key="conv_word_to_pdf_uploader"
            )
        else:
            target_ext = "pdf"
            uploaded_file = st.file_uploader(
                "Upload PDF Document to Re-process / Standardize:",
                type=["pdf"],
                key="conv_pdf_to_pdf_uploader"
            )
            pdf_process_mode = st.selectbox(
                "PDF Standardization Mode:",
                [
                    ("clean_flatten", "🛡️ Clean Syntax & Flatten Forms (Recommended)"),
                    ("optimize", "⚡ Optimize & Compress Internal Streams"),
                    ("flatten", "📄 Flatten Annotations & Form Fields Only")
                ],
                format_func=lambda x: x[1]
            )[0]

        if uploaded_file:
            orig_base = os.path.splitext(uploaded_file.name)[0]
            st.markdown("---")
            st.markdown("#### Custom Output File Name")
            st.caption("Rename the output file as desired. The system automatically preserves the correct extension.")

            default_name = f"{orig_base}_converted" if "Same" not in conv_mode else f"{orig_base}_clean"
            col_rename, col_ext = st.columns([4, 1])
            with col_rename:
                user_rename = st.text_input(
                    "Output File Name:",
                    value=default_name,
                    key="conv_rename_input"
                )
            with col_ext:
                st.markdown(f"<div style='margin-top: 30px; font-weight: bold; color: #10b981;'>.{target_ext}</div>", unsafe_allow_html=True)

            effective_name = sanitize_filename(user_rename, default_name=default_name, target_ext=target_ext)
            st.info(f"💾 File will download as: **`{effective_name}`**")

            if st.button("Process & Convert Document", type="primary", use_container_width=True):
                try:
                    with st.spinner("Processing document conversion..."):
                        file_bytes = uploaded_file.getvalue()
                        if conv_mode == "📄 PDF ➔ Word (.docx)":
                            docx_path = convert_pdf_to_docx(file_bytes)
                            with open(docx_path, "rb") as f:
                                result_bytes = f.read()
                            try:
                                os.remove(docx_path)
                            except Exception:
                                pass
                            mime_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                        elif conv_mode == "📝 Word (.docx) ➔ PDF (Vice Versa)":
                            import tempfile
                            temp_in = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
                            temp_in.write(file_bytes)
                            temp_in.close()
                            pdf_path = convert_docx_to_pdf(temp_in.name)
                            with open(pdf_path, "rb") as f:
                                result_bytes = f.read()
                            try:
                                os.remove(temp_in.name)
                                if os.path.exists(pdf_path):
                                    os.remove(pdf_path)
                            except Exception:
                                pass
                            mime_type = "application/pdf"
                        else:
                            pdf_path = process_pdf_to_pdf(file_bytes, mode=pdf_process_mode)
                            with open(pdf_path, "rb") as f:
                                result_bytes = f.read()
                            try:
                                if os.path.exists(pdf_path):
                                    os.remove(pdf_path)
                            except Exception:
                                pass
                            mime_type = "application/pdf"

                        st.session_state.doc_conv_result = {
                            "data": result_bytes,
                            "filename": effective_name,
                            "mime": mime_type
                        }
                        st.success(f"Conversion successful! File generated as **{effective_name}**.")
                except Exception as e:
                    st.error(f"Conversion failed: {e}")

        if "doc_conv_result" in st.session_state and st.session_state.doc_conv_result:
            res = st.session_state.doc_conv_result
            st.markdown("---")
            with st.container(border=True):
                st.subheader("Download Converted Document")
                st.write(f"**Filename:** `{res['filename']}` | **Size:** {len(res['data']) / 1024:.1f} KB")
                st.download_button(
                    label=f"Download {res['filename']}",
                    data=res["data"],
                    file_name=res["filename"],
                    mime=res["mime"],
                    type="primary",
                    use_container_width=True
                )