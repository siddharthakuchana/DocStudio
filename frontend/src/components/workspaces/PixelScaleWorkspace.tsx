'use client';

import React, { useState, useEffect } from 'react';
import FileDropZone from '../FileDropZone';
import {
  IMAGE_FORMAT_META,
  IMAGE_SIZE_PRESETS,
  ImageInfo,
  ImageOutputFormat,
  MAX_DIMENSION_PX,
  ResamplingMode,
  ResizeMode,
  ResizeResult,
  inspectImageFile,
  resizeImageFile,
  sanitizeImageFilename,
} from '@/lib/imageResizer';
import { Maximize2, Download, ArrowLeftRight, Image as ImageIcon } from 'lucide-react';

interface WorkspaceProps {
  setLoading: (b: boolean) => void;
  loading: boolean;
  setError: (s: string | null) => void;
  setSuccess: (s: string | null) => void;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function PixelScaleWorkspace({ setLoading, loading, setError, setSuccess }: WorkspaceProps) {
  const [file, setFile] = useState<File | null>(null);
  const [origUrl, setOrigUrl] = useState<string | null>(null);
  const [info, setInfo] = useState<ImageInfo | null>(null);

  const [width, setWidth] = useState<number>(3000);
  const [height, setHeight] = useState<number>(3000);
  const [lockAspect, setLockAspect] = useState<boolean>(false);
  const [mode, setMode] = useState<ResizeMode>('pad');
  const [outputFormat, setOutputFormat] = useState<'ORIGINAL' | ImageOutputFormat>('ORIGINAL');
  const [resampling, setResampling] = useState<ResamplingMode>('HIGH');
  const [quality, setQuality] = useState<number>(92);
  const [bgHex, setBgHex] = useState<string>('#FFFFFF');
  const [transparentPad, setTransparentPad] = useState<boolean>(false);
  const [outName, setOutName] = useState<string>('');

  const [alsoJpeg, setAlsoJpeg] = useState<boolean>(false);
  const [jpegSideQuality, setJpegSideQuality] = useState<number>(92);

  const [result, setResult] = useState<ResizeResult | null>(null);
  const [jpegResult, setJpegResult] = useState<ResizeResult | null>(null);

  useEffect(() => {
    return () => {
      if (origUrl) URL.revokeObjectURL(origUrl);
      if (result?.url) URL.revokeObjectURL(result.url);
      if (jpegResult?.url) URL.revokeObjectURL(jpegResult.url);
    };
  }, [origUrl, result, jpegResult]);

  const effectiveFormat: ImageOutputFormat = outputFormat === 'ORIGINAL' ? info?.format || 'PNG' : outputFormat;
  const supportsAlpha = IMAGE_FORMAT_META[effectiveFormat].supportsAlpha;
  const baseName = file ? file.name.replace(/\.[^.]+$/, '') : 'image';
  const effectiveFilename = sanitizeImageFilename(
    outName || `${baseName}_${width}x${height}`,
    IMAGE_FORMAT_META[effectiveFormat].ext,
    `${baseName}_${width}x${height}`,
  );

  const handleFile = async (files: File[]) => {
    const f = files[0];
    if (!f) return;
    setError(null);
    setSuccess(null);
    setResult(null);
    setJpegResult(null);
    try {
      const meta = await inspectImageFile(f);
      setFile(f);
      setOrigUrl(URL.createObjectURL(f));
      setInfo(meta);
      setWidth(meta.width);
      setHeight(meta.height);
      setOutName('');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to inspect image.');
    }
  };

  const handleWidthChange = (val: number) => {
    const clamped = Math.max(1, Math.min(MAX_DIMENSION_PX, Math.round(val) || 1));
    setWidth(clamped);
    if (lockAspect && info && info.width > 0) {
      setHeight(Math.max(1, Math.min(MAX_DIMENSION_PX, Math.round((clamped * info.height) / info.width))));
    }
  };

  const handleHeightChange = (val: number) => {
    const clamped = Math.max(1, Math.min(MAX_DIMENSION_PX, Math.round(val) || 1));
    setHeight(clamped);
    if (lockAspect && info && info.height > 0) {
      setWidth(Math.max(1, Math.min(MAX_DIMENSION_PX, Math.round((clamped * info.width) / info.height))));
    }
  };

  const handleResize = async () => {
    if (!file || !info) return;
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const mainRes = await resizeImageFile(file, {
        width,
        height,
        mode,
        outputFormat: effectiveFormat,
        resampling,
        quality,
        backgroundHex: bgHex,
        transparentPadding: transparentPad,
        outputFilename: effectiveFilename,
      });

      let sideJpeg: ResizeResult | null = null;
      if (alsoJpeg && effectiveFormat !== 'JPEG') {
        const jpegName = sanitizeImageFilename(
          outName || `${baseName}_${width}x${height}`,
          'jpg',
          `${baseName}_${width}x${height}`,
        );
        sideJpeg = await resizeImageFile(file, {
          width,
          height,
          mode,
          outputFormat: 'JPEG',
          resampling,
          quality: jpegSideQuality,
          backgroundHex: bgHex,
          transparentPadding: false,
          outputFilename: jpegName,
        });
      }

      setResult(mainRes);
      setJpegResult(sideJpeg);
      setSuccess(
        sideJpeg
          ? `Resized to ${mainRes.width.toLocaleString()} × ${mainRes.height.toLocaleString()} px (${mainRes.format} + JPEG).`
          : `Resized to ${mainRes.width.toLocaleString()} × ${mainRes.height.toLocaleString()} px (${formatSize(mainRes.sizeBytes)}).`,
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Image resize failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleMakeJpegCopy = async () => {
    if (!file || !result) return;
    setLoading(true);
    setError(null);
    try {
      const jpegName = sanitizeImageFilename(
        result.filename.replace(/\.[^.]+$/, ''),
        'jpg',
        `${baseName}_${result.width}x${result.height}`,
      );
      const sideJpeg = await resizeImageFile(file, {
        width: result.width,
        height: result.height,
        mode: result.mode,
        outputFormat: 'JPEG',
        resampling: result.resampling,
        quality: jpegSideQuality,
        backgroundHex: bgHex,
        transparentPadding: false,
        outputFilename: jpegName,
      });
      setJpegResult(sideJpeg);
      setSuccess(`JPEG copy ready: ${sideJpeg.filename} (${formatSize(sideJpeg.sizeBytes)}).`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'JPEG export failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="border-b border-white/[0.08] pb-4">
        <h3 className="text-base font-medium text-white flex items-center gap-2">
          <Maximize2 className="w-4 h-4 text-emerald-400" strokeWidth={1.5} />
          PixelScale · Image Resizer (Exact Pixels)
        </h3>
        <p className="text-xs text-zinc-400 mt-0.5">
          Resize images to exact dimensions (e.g. 3000 × 3000 px) locally in your browser with zero upload limits.
        </p>
      </div>

      {!file ? (
        <FileDropZone
          accept="image/png,image/jpeg,image/webp,image/bmp,image/gif"
          label="Drop an image (PNG, JPEG, WEBP, BMP) to resize"
          onFiles={handleFile}
        />
      ) : (
        <>
          <div className="p-3.5 rounded-xl bg-[#141415] border border-white/[0.08] flex flex-wrap items-center justify-between gap-3">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs font-mono flex-1">
              <div className="truncate">
                <span className="text-[10px] text-zinc-500 block uppercase">File</span>
                <span className="text-zinc-200 truncate block">{file.name}</span>
              </div>
              <div>
                <span className="text-[10px] text-zinc-500 block uppercase">Original</span>
                <span className="text-white tabular-nums">
                  {info ? `${info.width.toLocaleString()} × ${info.height.toLocaleString()} px` : '—'}
                </span>
              </div>
              <div>
                <span className="text-[10px] text-zinc-500 block uppercase">Size</span>
                <span className="text-zinc-200 tabular-nums">{formatSize(file.size)}</span>
              </div>
              <div>
                <span className="text-[10px] text-zinc-500 block uppercase">Format</span>
                <span className="text-emerald-400">{info?.format || '—'}</span>
              </div>
            </div>
            <button
              onClick={() => {
                setFile(null);
                setInfo(null);
                setResult(null);
                setJpegResult(null);
                setOrigUrl(null);
              }}
              className="text-xs text-zinc-500 hover:text-white transition-colors"
            >
              Change
            </button>
          </div>

          <div className="space-y-4 p-4 rounded-xl bg-[#141415] border border-white/[0.08]">
            <div>
              <span className="text-[11px] font-mono uppercase text-zinc-400 block mb-2">Quick Presets</span>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2">
                {IMAGE_SIZE_PRESETS.map((p) => (
                  <button
                    key={p.shortLabel}
                    type="button"
                    onClick={() => {
                      setWidth(p.width);
                      setHeight(p.height);
                    }}
                    title={p.label}
                    className={`px-2 py-1.5 rounded-lg text-[11px] font-mono border transition-colors ${
                      width === p.width && height === p.height
                        ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                        : 'bg-[#19191b] border-white/[0.08] text-zinc-300 hover:border-white/20 hover:text-white'
                    }`}
                  >
                    {p.shortLabel}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-[1fr_1fr_auto] gap-3 items-end">
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Width (px)</label>
                <input
                  type="number"
                  min={1}
                  max={MAX_DIMENSION_PX}
                  value={width}
                  onChange={(e) => handleWidthChange(parseInt(e.target.value, 10))}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
                />
              </div>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Height (px)</label>
                <input
                  type="number"
                  min={1}
                  max={MAX_DIMENSION_PX}
                  value={height}
                  onChange={(e) => handleHeightChange(parseInt(e.target.value, 10))}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
                />
              </div>
              <button
                type="button"
                onClick={() => {
                  setWidth(height);
                  setHeight(width);
                }}
                className="px-3 py-2 rounded-lg bg-[#232325] hover:bg-[#2b2b2f] border border-white/10 text-xs text-zinc-200 flex items-center justify-center gap-1.5"
              >
                <ArrowLeftRight className="w-3.5 h-3.5" /> Swap
              </button>
            </div>

            <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={lockAspect}
                onChange={(e) => setLockAspect(e.target.checked)}
                className="rounded bg-[#19191b] border-white/20"
              />
              Lock original aspect ratio ({info?.width}:{info?.height})
            </label>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Resize Mode</label>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as ResizeMode)}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-white/30"
                >
                  <option value="pad">Fit &amp; pad (exact W × H, no crop)</option>
                  <option value="crop">Fill &amp; center crop (exact W × H)</option>
                  <option value="exact">Stretch exact (W × H)</option>
                  <option value="contain">Fit inside (keep aspect, no pad)</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Output Format</label>
                <select
                  value={outputFormat}
                  onChange={(e) => setOutputFormat(e.target.value as 'ORIGINAL' | ImageOutputFormat)}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-white/30"
                >
                  <option value="ORIGINAL">Keep original ({info?.format || 'PNG'})</option>
                  <option value="PNG">PNG (Lossless)</option>
                  <option value="JPEG">JPEG (Compact)</option>
                  <option value="WEBP">WEBP (Modern)</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Resampling</label>
                <select
                  value={resampling}
                  onChange={(e) => setResampling(e.target.value as ResamplingMode)}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-white/30"
                >
                  <option value="HIGH">Smooth High Quality</option>
                  <option value="NEAREST">Nearest Neighbor (Pixel Art)</option>
                </select>
              </div>
            </div>

            {(mode === 'pad' || !supportsAlpha) && (
              <div className="flex flex-wrap items-center gap-4">
                <label className="flex items-center gap-2 text-xs text-zinc-300">
                  Background color:
                  <input
                    type="color"
                    value={bgHex}
                    onChange={(e) => setBgHex(e.target.value)}
                    className="w-7 h-7 rounded bg-transparent border border-white/10 cursor-pointer"
                  />
                  <span className="font-mono text-[11px] text-zinc-400">{bgHex}</span>
                </label>
                {mode === 'pad' && supportsAlpha && (
                  <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={transparentPad}
                      onChange={(e) => setTransparentPad(e.target.checked)}
                      className="rounded bg-[#19191b] border-white/20"
                    />
                    Transparent padding
                  </label>
                )}
              </div>
            )}

            {effectiveFormat !== 'PNG' && (
              <div>
                <div className="flex justify-between text-xs text-zinc-400 mb-1">
                  <span>{effectiveFormat} Quality</span>
                  <span className="font-mono text-zinc-200">{quality}%</span>
                </div>
                <input
                  type="range"
                  min={10}
                  max={100}
                  value={quality}
                  onChange={(e) => setQuality(parseInt(e.target.value, 10))}
                  className="w-full accent-zinc-200 cursor-pointer"
                />
              </div>
            )}

            <div>
              <label className="text-xs text-zinc-400 block mb-1">Output filename (optional)</label>
              <input
                type="text"
                value={outName}
                onChange={(e) => setOutName(e.target.value)}
                placeholder={`${baseName}_${width}x${height}`}
                className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
              />
              <span className="text-[11px] font-mono text-zinc-500 mt-1 block">Downloads as: {effectiveFilename}</span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-[2fr_1fr] gap-3 items-start">
            <button
              onClick={handleResize}
              disabled={loading || !file}
              className="w-full py-3 px-5 rounded-lg font-medium text-zinc-950 bg-zinc-100 hover:bg-white border border-white/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors text-xs flex items-center justify-center gap-2"
            >
              <Maximize2 className="w-3.5 h-3.5" />
              {mode === 'contain'
                ? `Resize (fit inside ${width.toLocaleString()} × ${height.toLocaleString()} px)`
                : `Resize to ${width.toLocaleString()} × ${height.toLocaleString()} px`}
            </button>

            <div className="p-2.5 rounded-lg bg-[#141415] border border-white/[0.08] space-y-2">
              {effectiveFormat !== 'JPEG' ? (
                <>
                  <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={alsoJpeg}
                      onChange={(e) => setAlsoJpeg(e.target.checked)}
                      className="rounded bg-[#19191b] border-white/20"
                    />
                    Also export as JPEG?
                  </label>
                  {alsoJpeg && (
                    <div className="space-y-1">
                      <div className="flex justify-between text-[10px] font-mono text-zinc-400">
                        <span>JPEG Quality</span>
                        <span>{jpegSideQuality}%</span>
                      </div>
                      <input
                        type="range"
                        min={10}
                        max={100}
                        value={jpegSideQuality}
                        onChange={(e) => setJpegSideQuality(parseInt(e.target.value, 10))}
                        className="w-full accent-emerald-400 cursor-pointer"
                      />
                    </div>
                  )}
                </>
              ) : (
                <p className="text-[11px] font-mono text-zinc-500">Output is already JPEG.</p>
              )}
            </div>
          </div>

          {result && (
            <div className="p-4 rounded-xl bg-[#141415] border border-white/[0.08] space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Output Pixels</span>
                  <span className="text-white tabular-nums">
                    {result.width.toLocaleString()} × {result.height.toLocaleString()} px
                  </span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Output Size</span>
                  <span className="text-white tabular-nums">{formatSize(result.sizeBytes)}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Format</span>
                  <span className="text-emerald-400">{result.format}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Scale Factor</span>
                  <span className="text-zinc-200 tabular-nums">
                    {(result.width / result.origWidth).toFixed(2)}× / {(result.height / result.origHeight).toFixed(2)}×
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {origUrl && (
                  <div className="space-y-1">
                    <img src={origUrl} alt="Original" className="w-full max-h-64 object-contain rounded-lg border border-white/[0.08] bg-black/40" />
                    <p className="text-[11px] font-mono text-zinc-500 text-center">
                      Original ({result.origWidth.toLocaleString()} × {result.origHeight.toLocaleString()} px)
                    </p>
                  </div>
                )}
                <div className="space-y-1">
                  <img src={result.url} alt="Resized" className="w-full max-h-64 object-contain rounded-lg border border-white/[0.08] bg-black/40" />
                  <p className="text-[11px] font-mono text-emerald-400 text-center">
                    Resized ({result.width.toLocaleString()} × {result.height.toLocaleString()} px)
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-[2fr_1fr] gap-3">
                <a
                  href={result.url}
                  download={result.filename}
                  className="py-2.5 px-4 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 font-medium text-xs flex items-center justify-center gap-2 transition-colors"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download {result.filename} ({formatSize(result.sizeBytes)})
                </a>

                {result.format !== 'JPEG' &&
                  (jpegResult ? (
                    <a
                      href={jpegResult.url}
                      download={jpegResult.filename}
                      className="py-2.5 px-4 rounded-lg bg-[#232325] hover:bg-[#2b2b2f] border border-white/10 text-zinc-100 font-medium text-xs flex items-center justify-center gap-2 transition-colors"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Download JPEG ({formatSize(jpegResult.sizeBytes)})
                    </a>
                  ) : (
                    <button
                      type="button"
                      onClick={handleMakeJpegCopy}
                      disabled={loading}
                      className="py-2.5 px-4 rounded-lg bg-[#232325] hover:bg-[#2b2b2f] border border-white/10 text-zinc-100 font-medium text-xs flex items-center justify-center gap-2 transition-colors disabled:opacity-40"
                    >
                      <ImageIcon className="w-3.5 h-3.5" />
                      Need JPEG too?
                    </button>
                  ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
