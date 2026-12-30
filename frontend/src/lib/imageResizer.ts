export type ImageOutputFormat = 'PNG' | 'JPEG' | 'WEBP';
export type ResizeMode = 'pad' | 'crop' | 'exact' | 'contain';
export type ResamplingMode = 'HIGH' | 'NEAREST';

export const MAX_DIMENSION_PX = 12000;
export const MAX_TOTAL_PIXELS = 100_000_000;

export const IMAGE_FORMAT_META: Record<ImageOutputFormat, { ext: string; mime: string; supportsAlpha: boolean }> = {
  PNG: { ext: 'png', mime: 'image/png', supportsAlpha: true },
  JPEG: { ext: 'jpg', mime: 'image/jpeg', supportsAlpha: false },
  WEBP: { ext: 'webp', mime: 'image/webp', supportsAlpha: true },
};

export const IMAGE_SIZE_PRESETS: Array<{ label: string; shortLabel: string; width: number; height: number }> = [
  { label: '3000 × 3000 (Print / Cover)', shortLabel: '3000 × 3000', width: 3000, height: 3000 },
  { label: '1080 × 1080 (Square)', shortLabel: '1080 × 1080', width: 1080, height: 1080 },
  { label: '1920 × 1080 (Full HD)', shortLabel: '1920 × 1080', width: 1920, height: 1080 },
  { label: '1280 × 720 (HD)', shortLabel: '1280 × 720', width: 1280, height: 720 },
  { label: '2560 × 1440 (QHD)', shortLabel: '2560 × 1440', width: 2560, height: 1440 },
  { label: '512 × 512 (Icon)', shortLabel: '512 × 512', width: 512, height: 512 },
];

export interface ImageInfo {
  width: number;
  height: number;
  sizeBytes: number;
  format: ImageOutputFormat;
}

export interface ResizeOptions {
  width: number;
  height: number;
  mode: ResizeMode;
  outputFormat: ImageOutputFormat;
  resampling: ResamplingMode;
  quality: number; // 10-100
  backgroundHex: string;
  transparentPadding: boolean;
  outputFilename?: string;
}

export interface ResizeResult {
  blob: Blob;
  url: string;
  filename: string;
  format: ImageOutputFormat;
  mimeType: string;
  width: number;
  height: number;
  origWidth: number;
  origHeight: number;
  sizeBytes: number;
  origSizeBytes: number;
  mode: ResizeMode;
  resampling: ResamplingMode;
}

export function sanitizeImageFilename(name: string, targetExt: string, fallback = 'resized_image'): string {
  const cleanExt = targetExt.replace(/^\./, '').toLowerCase();
  const stripped = (name || '')
    .trim()
    .replace(/\.(png|jpe?g|webp|bmp|tiff?|gif)$/i, '')
    .replace(/[\\/*?:"<>|]/g, '_')
    .replace(/^[.\s]+|[.\s]+$/g, '');
  return `${stripped || fallback}.${cleanExt}`;
}

export function inferFormatFromFile(file: File): ImageOutputFormat {
  const type = (file.type || '').toLowerCase();
  if (type === 'image/jpeg' || /\.jpe?g$/i.test(file.name)) return 'JPEG';
  if (type === 'image/webp' || /\.webp$/i.test(file.name)) return 'WEBP';
  return 'PNG';
}

function loadImageElement(file: File): Promise<{ img: HTMLImageElement; objectUrl: string }> {
  return new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => resolve({ img, objectUrl });
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error('Could not decode the uploaded image in this browser.'));
    };
    img.src = objectUrl;
  });
}

export async function inspectImageFile(file: File): Promise<ImageInfo> {
  const { img, objectUrl } = await loadImageElement(file);
  try {
    return {
      width: img.naturalWidth,
      height: img.naturalHeight,
      sizeBytes: file.size,
      format: inferFormatFromFile(file),
    };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function resizeImageFile(file: File, options: ResizeOptions): Promise<ResizeResult> {
  const targetW = Math.round(options.width);
  const targetH = Math.round(options.height);
  if (!Number.isFinite(targetW) || !Number.isFinite(targetH) || targetW < 1 || targetH < 1) {
    throw new Error('Width and height must both be at least 1 px.');
  }
  if (targetW > MAX_DIMENSION_PX || targetH > MAX_DIMENSION_PX) {
    throw new Error(`Width and height cannot exceed ${MAX_DIMENSION_PX.toLocaleString()} px.`);
  }
  if (targetW * targetH > MAX_TOTAL_PIXELS) {
    throw new Error(`Requested size exceeds the ${MAX_TOTAL_PIXELS / 1_000_000} MP browser safety limit.`);
  }

  const meta = IMAGE_FORMAT_META[options.outputFormat];
  const { img, objectUrl } = await loadImageElement(file);
  try {
    const origW = img.naturalWidth;
    const origH = img.naturalHeight;
    let outW = targetW;
    let outH = targetH;

    if (options.mode === 'contain') {
      const ratio = Math.min(targetW / origW, targetH / origH);
      outW = Math.max(1, Math.round(origW * ratio));
      outH = Math.max(1, Math.round(origH * ratio));
    }

    const canvas = document.createElement('canvas');
    canvas.width = outW;
    canvas.height = outH;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new Error('Canvas 2D context is not available in this browser.');
    }

    if (options.resampling === 'NEAREST') {
      ctx.imageSmoothingEnabled = false;
    } else {
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
    }

    const keepTransparent = meta.supportsAlpha && options.mode === 'pad' && options.transparentPadding;
    if (!meta.supportsAlpha || (options.mode === 'pad' && !keepTransparent)) {
      ctx.fillStyle = options.backgroundHex || '#FFFFFF';
      ctx.fillRect(0, 0, outW, outH);
    }

    if (options.mode === 'exact' || options.mode === 'contain') {
      ctx.drawImage(img, 0, 0, outW, outH);
    } else if (options.mode === 'pad') {
      const scale = Math.min(outW / origW, outH / origH);
      const drawW = Math.max(1, Math.round(origW * scale));
      const drawH = Math.max(1, Math.round(origH * scale));
      const dx = Math.floor((outW - drawW) / 2);
      const dy = Math.floor((outH - drawH) / 2);
      ctx.drawImage(img, dx, dy, drawW, drawH);
    } else {
      // Center crop fill
      const scale = Math.max(outW / origW, outH / origH);
      const cropW = outW / scale;
      const cropH = outH / scale;
      const sx = (origW - cropW) / 2;
      const sy = (origH - cropH) / 2;
      ctx.drawImage(img, sx, sy, cropW, cropH, 0, 0, outW, outH);
    }

    const q = Math.max(0.1, Math.min(1, options.quality / 100));
    const blob = await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(
        (b) => {
          if (!b) reject(new Error(`Browser failed to encode ${options.outputFormat} output.`));
          else resolve(b);
        },
        meta.mime,
        options.outputFormat === 'PNG' ? undefined : q,
      );
    });

    const baseName = file.name.replace(/\.[^.]+$/, '') || 'image';
    const defaultOut = `${baseName}_${outW}x${outH}`;
    const filename = sanitizeImageFilename(options.outputFilename || defaultOut, meta.ext, defaultOut);

    return {
      blob,
      url: URL.createObjectURL(blob),
      filename,
      format: options.outputFormat,
      mimeType: meta.mime,
      width: outW,
      height: outH,
      origWidth: origW,
      origHeight: origH,
      sizeBytes: blob.size,
      origSizeBytes: file.size,
      mode: options.mode,
      resampling: options.resampling,
    };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}
