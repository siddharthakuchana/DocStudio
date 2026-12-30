"""
Image Resizer Engine for DOCstudioPro.
Resizes images to exact pixel dimensions (e.g. 3000 x 3000 px) with selectable
fit/crop/pad/stretch modes, resampling filters, DPI metadata, and format conversion.
"""

import io
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageOps

SUPPORTED_IMAGE_EXTENSIONS: List[str] = ["png", "jpg", "jpeg", "webp", "bmp", "tiff", "tif"]
MAX_DIMENSION_PX = 12000
MAX_TOTAL_PIXELS = 100_000_000  # 100 MP safety cap

OUTPUT_FORMATS: Dict[str, Dict[str, str]] = {
    "PNG": {"ext": "png", "mime": "image/png", "pillow_fmt": "PNG"},
    "JPEG": {"ext": "jpg", "mime": "image/jpeg", "pillow_fmt": "JPEG"},
    "WEBP": {"ext": "webp", "mime": "image/webp", "pillow_fmt": "WEBP"},
    "TIFF": {"ext": "tiff", "mime": "image/tiff", "pillow_fmt": "TIFF"},
    "BMP": {"ext": "bmp", "mime": "image/bmp", "pillow_fmt": "BMP"},
}

RESIZE_MODES: List[str] = ["exact", "pad", "crop", "contain"]

RESAMPLING_FILTERS: Dict[str, Any] = {
    "LANCZOS": Image.Resampling.LANCZOS,
    "BICUBIC": Image.Resampling.BICUBIC,
    "BILINEAR": Image.Resampling.BILINEAR,
    "NEAREST": Image.Resampling.NEAREST,
}

SIZE_PRESETS: List[Tuple[str, int, int]] = [
    ("3000 × 3000 (Print / Cover)", 3000, 3000),
    ("1080 × 1080 (Square)", 1080, 1080),
    ("1920 × 1080 (Full HD)", 1920, 1080),
    ("1280 × 720 (HD)", 1280, 720),
    ("2560 × 1440 (QHD)", 2560, 1440),
    ("512 × 512 (Icon)", 512, 512),
]


def _normalize_format_key(fmt_or_ext: Optional[str]) -> str:
    """Map an extension or Pillow format string to a canonical OUTPUT_FORMATS key."""
    token = (fmt_or_ext or "PNG").strip().upper().lstrip(".")
    if token == "JPG":
        return "JPEG"
    if token == "TIF":
        return "TIFF"
    if token in OUTPUT_FORMATS:
        return token
    return "PNG"


def _parse_hex_color(hex_color: str) -> Tuple[int, int, int]:
    """Parse `#RRGGBB` or `#RGB` hex color into an RGB tuple."""
    clean = (hex_color or "#FFFFFF").strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", clean):
        raise ValueError(f"Invalid background hex color: '{hex_color}'. Use #RRGGBB.")
    return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))


def sanitize_image_filename(
    name: str,
    target_ext: str,
    default_name: str = "resized_image",
) -> str:
    """Clean an output image filename and enforce the target extension."""
    clean_ext = target_ext.lstrip(".").lower()
    ext_pattern = r"\.(" + "|".join(SUPPORTED_IMAGE_EXTENSIONS) + r")$"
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


def inspect_image_bytes(image_bytes: bytes) -> Dict[str, Any]:
    """Read image dimensions, format, mode, and DPI without modifying bytes."""
    if not image_bytes:
        raise ValueError("Uploaded image file is empty.")
    with Image.open(io.BytesIO(image_bytes)) as raw:
        oriented = ImageOps.exif_transpose(raw)
        dpi_info = raw.info.get("dpi")
        return {
            "width": oriented.width,
            "height": oriented.height,
            "format": _normalize_format_key(raw.format),
            "mode": raw.mode,
            "size_bytes": len(image_bytes),
            "has_alpha": oriented.mode in ("RGBA", "LA") or (
                oriented.mode == "P" and "transparency" in oriented.info
            ),
            "dpi": (round(dpi_info[0]), round(dpi_info[1])) if isinstance(dpi_info, tuple) and len(dpi_info) == 2 else None,
        }


def _flatten_alpha(img: Image.Image, bg_rgb: Tuple[int, int, int]) -> Image.Image:
    """Composite transparent pixels onto a solid RGB background."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, bg_rgb)
        canvas.paste(rgba, mask=rgba.split()[3])
        return canvas
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def resize_image_bytes(
    image_bytes: bytes,
    filename: str,
    width: int,
    height: int,
    mode: str = "pad",
    output_format: Optional[str] = None,
    resampling: str = "LANCZOS",
    quality: int = 92,
    dpi: Optional[int] = None,
    background_hex: str = "#FFFFFF",
    transparent_padding: bool = False,
    output_filename: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resize an image to `width x height` pixels according to `mode`:
    - `exact`: stretch/scale directly to `(width, height)`
    - `pad`: preserve aspect ratio inside `(width, height)` and pad remaining space
    - `crop`: preserve aspect ratio, fill `(width, height)`, and center-crop overflow
    - `contain`: preserve aspect ratio and fit inside `(width, height)` without padding
    """
    if not image_bytes:
        raise ValueError("Uploaded image file is empty.")

    target_w = int(width)
    target_h = int(height)
    if target_w < 1 or target_h < 1:
        raise ValueError("Width and height must both be at least 1 px.")
    if target_w > MAX_DIMENSION_PX or target_h > MAX_DIMENSION_PX:
        raise ValueError(f"Width and height cannot exceed {MAX_DIMENSION_PX:,} px.")
    if target_w * target_h > MAX_TOTAL_PIXELS:
        raise ValueError(f"Requested size exceeds the {MAX_TOTAL_PIXELS // 1_000_000} megapixel safety limit.")

    mode_key = (mode or "pad").strip().lower()
    if mode_key not in RESIZE_MODES:
        raise ValueError(f"Invalid resize mode '{mode}'. Choose from: {', '.join(RESIZE_MODES)}.")

    filter_key = (resampling or "LANCZOS").strip().upper()
    if filter_key not in RESAMPLING_FILTERS:
        raise ValueError(f"Invalid resampling filter '{resampling}'.")
    resample_enum = RESAMPLING_FILTERS[filter_key]

    quality_val = max(10, min(100, int(quality)))
    bg_rgb = _parse_hex_color(background_hex)

    with Image.open(io.BytesIO(image_bytes)) as raw:
        orig_fmt_key = _normalize_format_key(raw.format or os.path.splitext(filename)[1])
        img = ImageOps.exif_transpose(raw)
        orig_w, orig_h = img.size

        target_fmt_key = _normalize_format_key(output_format) if output_format else orig_fmt_key
        fmt_meta = OUTPUT_FORMATS[target_fmt_key]
        supports_alpha = target_fmt_key in ("PNG", "WEBP", "TIFF")

        # Keep alpha if source has alpha or user requested transparent padding on a format that allows it
        src_has_alpha = img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        )
        work_with_alpha = supports_alpha and (
            src_has_alpha or (mode_key == "pad" and transparent_padding)
        )
        working = img.convert("RGBA" if work_with_alpha else "RGB")

        if mode_key == "exact":
            result_img = working.resize((target_w, target_h), resample=resample_enum)
        elif mode_key == "crop":
            result_img = ImageOps.fit(working, (target_w, target_h), method=resample_enum)
        elif mode_key == "contain":
            result_img = ImageOps.contain(working, (target_w, target_h), method=resample_enum)
        else:  # "pad"
            contained = ImageOps.contain(working, (target_w, target_h), method=resample_enum)
            if work_with_alpha and transparent_padding:
                canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
            elif work_with_alpha:
                canvas = Image.new("RGBA", (target_w, target_h), (*bg_rgb, 255))
            else:
                canvas = Image.new("RGB", (target_w, target_h), bg_rgb)
            offset_x = (target_w - contained.width) // 2
            offset_y = (target_h - contained.height) // 2
            if contained.mode == "RGBA":
                canvas.paste(contained, (offset_x, offset_y), mask=contained.split()[3])
            else:
                canvas.paste(contained, (offset_x, offset_y))
            result_img = canvas

        if not supports_alpha:
            result_img = _flatten_alpha(result_img, bg_rgb)

        save_kwargs: Dict[str, Any] = {}
        if target_fmt_key == "JPEG":
            save_kwargs["quality"] = quality_val
            save_kwargs["optimize"] = True
        elif target_fmt_key == "WEBP":
            save_kwargs["quality"] = quality_val
        elif target_fmt_key == "PNG":
            save_kwargs["optimize"] = True

        if dpi is not None and int(dpi) > 0 and target_fmt_key in ("PNG", "JPEG", "TIFF", "BMP"):
            save_kwargs["dpi"] = (int(dpi), int(dpi))

        buf = io.BytesIO()
        result_img.save(buf, format=fmt_meta["pillow_fmt"], **save_kwargs)
        out_bytes = buf.getvalue()
        out_w, out_h = result_img.size

    base_name = os.path.splitext(os.path.basename(filename or "image"))[0] or "image"
    default_out = f"{base_name}_{out_w}x{out_h}"
    final_name = sanitize_image_filename(
        output_filename or default_out,
        target_ext=fmt_meta["ext"],
        default_name=default_out,
    )

    return {
        "image_bytes": out_bytes,
        "output_filename": final_name,
        "format": target_fmt_key,
        "mime_type": fmt_meta["mime"],
        "width": out_w,
        "height": out_h,
        "orig_width": orig_w,
        "orig_height": orig_h,
        "size_bytes": len(out_bytes),
        "orig_size_bytes": len(image_bytes),
        "mode": mode_key,
        "resampling": filter_key,
        "dpi": int(dpi) if dpi is not None and int(dpi) > 0 else None,
    }
