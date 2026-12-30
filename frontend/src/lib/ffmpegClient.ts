'use client';

import { FFmpeg } from '@ffmpeg/ffmpeg';
import { toBlobURL } from '@ffmpeg/util';

export type AudioOutputFormat = 'mp3' | 'wav' | 'flac' | 'm4a' | 'ogg';

export const BITRATE_OPTIONS = [64, 96, 128, 192, 256, 320];
export const SAMPLE_RATE_OPTIONS = [22050, 44100, 48000];
export const SUPPORTED_VIDEO_EXTS = ['mp4', 'mov', 'mkv', 'avi', 'webm', 'flv', 'wmv', 'm4v', '3gp', 'mpeg', 'mpg', 'ts', 'ogv'];
export const SUPPORTED_AUDIO_EXTS = ['mp3', 'wav', 'flac', 'm4a', 'aac', 'ogg', 'opus', 'wma'];
export const MAX_URL_DOWNLOAD_BYTES = 250 * 1024 * 1024; // 250 MB

export const AUDIO_FORMAT_META: Record<AudioOutputFormat, { label: string; ext: string; mime: string }> = {
  mp3: { label: 'MP3', ext: 'mp3', mime: 'audio/mpeg' },
  wav: { label: 'WAV', ext: 'wav', mime: 'audio/wav' },
  flac: { label: 'FLAC', ext: 'flac', mime: 'audio/flac' },
  m4a: { label: 'M4A', ext: 'm4a', mime: 'audio/mp4' },
  ogg: { label: 'OGG', ext: 'ogg', mime: 'audio/ogg' },
};

const CORE_CDN_ESM = 'https://cdn.jsdelivr.net/npm/@ffmpeg/core@0.13.0/dist/esm';

const BLOCKED_DRM_DOMAINS: Record<string, string> = {
  'spotify.com': 'Spotify',
  'spotify.link': 'Spotify',
  'spoti.fi': 'Spotify',
  'music.apple.com': 'Apple Music',
  'tidal.com': 'Tidal',
  'deezer.com': 'Deezer',
  'pandora.com': 'Pandora',
};

let ffmpegInstance: FFmpeg | null = null;
let ffmpegLoadPromise: Promise<FFmpeg> | null = null;
let serialQueue: Promise<unknown> = Promise.resolve();

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatTimestamp(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) return '00:00';
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) {
    return `${String(hours).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
  }
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export function parseTimestamp(value: string): number {
  const text = (value || '').trim();
  if (!text) throw new Error('Timestamp cannot be empty.');
  const parts = text.split(':');
  if (parts.length > 3) throw new Error(`Invalid timestamp "${value}". Use SS, MM:SS, or HH:MM:SS.`);
  const nums = parts.map((p) => Number(p));
  if (nums.some((n) => !Number.isFinite(n) || n < 0)) {
    throw new Error(`Invalid timestamp "${value}". Use non-negative numbers like 45, 01:30, or 01:02:15.`);
  }
  if (nums.length === 1) return nums[0];
  if (nums.length === 2) {
    if (nums[1] >= 60) throw new Error(`Seconds must be less than 60 in "${value}".`);
    return nums[0] * 60 + nums[1];
  }
  if (nums[1] >= 60 || nums[2] >= 60) {
    throw new Error(`Minutes and seconds must be less than 60 in "${value}".`);
  }
  return nums[0] * 3600 + nums[1] * 60 + nums[2];
}

export function normalizeAudioFormat(extOrFmt: string | null | undefined): AudioOutputFormat {
  const token = (extOrFmt || 'mp3').trim().toLowerCase().replace(/^\./, '');
  if (token === 'mpeg') return 'mp3';
  if (token === 'aac') return 'm4a';
  if (token in AUDIO_FORMAT_META) return token as AudioOutputFormat;
  return 'mp3';
}

export function sanitizeAudioFilename(name: string, targetExt: string, fallback = 'extracted_audio'): string {
  const cleanExt = targetExt.replace(/^\./, '').toLowerCase();
  const known = Array.from(new Set([...SUPPORTED_AUDIO_EXTS, ...SUPPORTED_VIDEO_EXTS]));
  const extRegex = new RegExp(`\\.(${known.join('|')})$`, 'i');
  const stripped = (name || '')
    .trim()
    .replace(extRegex, '')
    .replace(/[\\/*?:"<>|]/g, '_')
    .replace(/^[.\s]+|[.\s]+$/g, '');
  return `${stripped || fallback}.${cleanExt}`;
}

export function validatePublicMediaUrl(rawUrl: string): string {
  const url = (rawUrl || '').trim();
  if (!url) throw new Error('Please enter a media URL.');
  if (url.toLowerCase().startsWith('spotify:')) {
    throw new Error('Spotify links are not supported because Spotify streams are DRM-protected.');
  }
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new Error('Please enter a valid http:// or https:// URL.');
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Only http:// and https:// URLs are supported.');
  }
  const host = parsed.hostname.toLowerCase().replace(/\.$/, '');
  for (const [domain, label] of Object.entries(BLOCKED_DRM_DOMAINS)) {
    if (host === domain || host.endsWith(`.${domain}`)) {
      throw new Error(`${label} links are not supported because ${label} streams are DRM-protected.`);
    }
  }
  if (host.startsWith('music.amazon.') || host.includes('.music.amazon.')) {
    throw new Error('Amazon Music links are not supported because Amazon Music streams are DRM-protected.');
  }
  if (
    host === 'localhost' ||
    host === 'localhost.localdomain' ||
    host.endsWith('.local') ||
    /^127\./.test(host) ||
    /^10\./.test(host) ||
    /^192\.168\./.test(host) ||
    /^169\.254\./.test(host) ||
    /^172\.(1[6-9]|2\d|3[0-1])\./.test(host) ||
    host === '0.0.0.0' ||
    host === '[::1]'
  ) {
    throw new Error('Local or private network URLs are not allowed.');
  }
  return url;
}

export async function probeMediaDuration(source: File | Blob, kind: 'video' | 'audio'): Promise<number | null> {
  if (typeof document === 'undefined') return null;
  return new Promise((resolve) => {
    const url = URL.createObjectURL(source);
    const el = document.createElement(kind);
    el.preload = 'metadata';
    const done = (dur: number | null) => {
      el.removeAttribute('src');
      el.load();
      URL.revokeObjectURL(url);
      resolve(dur);
    };
    const timer = window.setTimeout(() => done(null), 5000);
    el.onloadedmetadata = () => {
      window.clearTimeout(timer);
      done(Number.isFinite(el.duration) && el.duration > 0 ? el.duration : null);
    };
    el.onerror = () => {
      window.clearTimeout(timer);
      done(null);
    };
    el.src = url;
  });
}

async function getFFmpeg(onStatus?: (msg: string) => void): Promise<FFmpeg> {
  if (ffmpegInstance && ffmpegInstance.loaded) return ffmpegInstance;
  if (ffmpegLoadPromise) return ffmpegLoadPromise;

  ffmpegLoadPromise = (async () => {
    onStatus?.('Loading FFmpeg WebAssembly engine (first run only)…');
    const ffmpeg = new FFmpeg();
    const coreURL = await toBlobURL(`${CORE_CDN_ESM}/ffmpeg-core.js`, 'text/javascript');
    const wasmURL = await toBlobURL(`${CORE_CDN_ESM}/ffmpeg-core.wasm`, 'application/wasm');
    await ffmpeg.load({ coreURL, wasmURL, threads: 1 });
    ffmpegInstance = ffmpeg;
    return ffmpeg;
  })().catch((err) => {
    ffmpegLoadPromise = null;
    throw err;
  });

  return ffmpegLoadPromise;
}

function runSerialized<T>(task: () => Promise<T>): Promise<T> {
  const next = serialQueue.then(task, task);
  serialQueue = next.then(
    () => undefined,
    () => undefined,
  );
  return next;
}

function fileDataToUint8Array(data: Uint8Array | string): Uint8Array<ArrayBuffer> {
  if (typeof data === 'string') {
    const encoded = new TextEncoder().encode(data);
    return new Uint8Array(encoded);
  }
  const copy = new Uint8Array(data.byteLength);
  copy.set(data);
  return copy;
}

export interface AudioConvertOptions {
  input: File | Blob;
  filename: string;
  outputFormat: 'mp3' | 'wav' | 'flac';
  outputFilename?: string;
  bitrateKbps?: number;
  sampleRate?: number | null;
  channels?: number | null;
  wavBitDepth?: 16 | 24;
  flacCompressionLevel?: number;
  startTime?: number | null;
  endTime?: number | null;
  normalizeVolume?: boolean;
  id3Title?: string;
  id3Artist?: string;
  id3Album?: string;
  onStatus?: (msg: string) => void;
  onProgress?: (pct: number) => void;
}

export interface AudioConvertResult {
  blob: Blob;
  url: string;
  filename: string;
  format: AudioOutputFormat;
  formatLabel: string;
  mimeType: string;
  sizeBytes: number;
  inputSizeBytes: number;
  reductionPercent: number;
  qualitySummary: string;
  durationSeconds: number | null;
}

export async function convertMediaToAudio(opts: AudioConvertOptions): Promise<AudioConvertResult> {
  return runSerialized(async () => {
    const ffmpeg = await getFFmpeg(opts.onStatus);
    const fmtMeta = AUDIO_FORMAT_META[opts.outputFormat];
    const inExt = (opts.filename.split('.').pop() || 'mp4').toLowerCase().replace(/[^a-z0-9]/g, '') || 'mp4';
    const uid = `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    const inPath = `in_${uid}.${inExt}`;
    const outPath = `out_${uid}.${fmtMeta.ext}`;

    const stderrLines: string[] = [];
    const onLog = ({ message }: { message: string }) => {
      stderrLines.push(message);
      if (stderrLines.length > 40) stderrLines.shift();
    };
    const onProg = ({ progress }: { progress: number }) => {
      if (opts.onProgress && Number.isFinite(progress)) {
        opts.onProgress(Math.max(0, Math.min(100, Math.round(progress * 100))));
      }
    };

    ffmpeg.on('log', onLog);
    ffmpeg.on('progress', onProg);

    try {
      opts.onStatus?.('Reading input file into memory…');
      const inputBytes = new Uint8Array(await opts.input.arrayBuffer());
      await ffmpeg.writeFile(inPath, inputBytes);

      const args: string[] = ['-hide_banner'];
      if (opts.startTime !== null && opts.startTime !== undefined && opts.startTime > 0) {
        args.push('-ss', opts.startTime.toFixed(3));
      }
      args.push('-i', inPath);
      if (opts.endTime !== null && opts.endTime !== undefined && opts.endTime > 0) {
        const dur = opts.endTime - (opts.startTime || 0);
        if (dur <= 0) throw new Error('End time must be greater than start time.');
        args.push('-t', dur.toFixed(3));
      }

      args.push('-vn', '-map', '0:a:0');

      if (opts.outputFormat === 'mp3') {
        args.push('-acodec', 'libmp3lame', '-b:a', `${opts.bitrateKbps ?? 192}k`);
      } else if (opts.outputFormat === 'wav') {
        args.push('-acodec', opts.wavBitDepth === 24 ? 'pcm_s24le' : 'pcm_s16le');
      } else {
        args.push(
          '-acodec',
          'flac',
          '-compression_level',
          String(opts.flacCompressionLevel ?? 5),
          '-frame_size',
          '4096',
        );
      }

      if (opts.sampleRate) args.push('-ar', String(opts.sampleRate));
      if (opts.channels) args.push('-ac', String(opts.channels));

      if (opts.normalizeVolume) {
        if (opts.outputFormat === 'flac') {
          args.push('-af', 'loudnorm=I=-16:TP=-1.5:LRA=11,asetnsamples=n=4096:p=0');
        } else {
          args.push('-af', 'loudnorm=I=-16:TP=-1.5:LRA=11');
        }
      }

      if (opts.id3Title?.trim()) args.push('-metadata', `title=${opts.id3Title.trim()}`);
      if (opts.id3Artist?.trim()) args.push('-metadata', `artist=${opts.id3Artist.trim()}`);
      if (opts.id3Album?.trim()) args.push('-metadata', `album=${opts.id3Album.trim()}`);
      if (opts.outputFormat === 'mp3') args.push('-id3v2_version', '3');

      args.push(outPath);

      opts.onStatus?.(`Encoding ${fmtMeta.label} audio locally…`);
      const exitCode = await ffmpeg.exec(args);
      if (exitCode !== 0) {
        const joined = stderrLines.join('\n');
        if (/matches no streams|Stream map .* matches no streams/i.test(joined)) {
          throw new Error('This media file does not contain an audio track to extract.');
        }
        throw new Error(`FFmpeg conversion failed (code ${exitCode}). ${stderrLines.slice(-3).join(' ')}`);
      }

      const rawOut = await ffmpeg.readFile(outPath);
      const outBytes = fileDataToUint8Array(rawOut);
      if (outBytes.byteLength === 0) {
        throw new Error(`Conversion produced an empty ${fmtMeta.label} file.`);
      }

      const blob = new Blob([outBytes], { type: fmtMeta.mime });
      const baseName = opts.filename.replace(/\.[^.]+$/, '') || 'extracted_audio';
      const finalName = sanitizeAudioFilename(opts.outputFilename || baseName, fmtMeta.ext, baseName);
      const durationSeconds = await probeMediaDuration(blob, 'audio');
      const reductionPercent =
        opts.input.size > 0 ? Number((((opts.input.size - blob.size) / opts.input.size) * 100).toFixed(1)) : 0;

      const qualitySummary =
        opts.outputFormat === 'mp3'
          ? `${opts.bitrateKbps ?? 192} kbps`
          : opts.outputFormat === 'wav'
            ? `${opts.wavBitDepth ?? 16}-bit PCM`
            : `Lossless (level ${opts.flacCompressionLevel ?? 5})`;

      return {
        blob,
        url: URL.createObjectURL(blob),
        filename: finalName,
        format: opts.outputFormat,
        formatLabel: fmtMeta.label,
        mimeType: fmtMeta.mime,
        sizeBytes: blob.size,
        inputSizeBytes: opts.input.size,
        reductionPercent,
        qualitySummary,
        durationSeconds,
      };
    } finally {
      ffmpeg.off('log', onLog);
      ffmpeg.off('progress', onProg);
      await ffmpeg.deleteFile(inPath).catch(() => {});
      await ffmpeg.deleteFile(outPath).catch(() => {});
    }
  });
}

export interface ExtendAudioOptions {
  file: File;
  origDurationSeconds: number;
  targetTotalSeconds: number;
  outputFormat: AudioOutputFormat;
  outputFilename?: string;
  bitrateKbps?: number;
  wavBitDepth?: 16 | 24;
  flacCompressionLevel?: number;
  fadeOutSeconds?: number;
  onStatus?: (msg: string) => void;
  onProgress?: (pct: number) => void;
}

export interface ExtendAudioResult {
  blob: Blob;
  url: string;
  filename: string;
  format: AudioOutputFormat;
  formatLabel: string;
  mimeType: string;
  sizeBytes: number;
  origDurationSeconds: number;
  addedSilenceSeconds: number;
  durationSeconds: number;
}

export async function extendAudioWithSilence(opts: ExtendAudioOptions): Promise<ExtendAudioResult> {
  if (opts.targetTotalSeconds <= opts.origDurationSeconds) {
    throw new Error(
      `Target length (${formatTimestamp(opts.targetTotalSeconds)}) must be longer than the original track (${formatTimestamp(opts.origDurationSeconds)}).`,
    );
  }

  return runSerialized(async () => {
    const ffmpeg = await getFFmpeg(opts.onStatus);
    const fmtMeta = AUDIO_FORMAT_META[opts.outputFormat];
    const inExt = (opts.file.name.split('.').pop() || 'mp3').toLowerCase().replace(/[^a-z0-9]/g, '') || 'mp3';
    const uid = `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    const inPath = `pad_in_${uid}.${inExt}`;
    const outPath = `pad_out_${uid}.${fmtMeta.ext}`;

    const stderrLines: string[] = [];
    const onLog = ({ message }: { message: string }) => {
      stderrLines.push(message);
      if (stderrLines.length > 40) stderrLines.shift();
    };
    const onProg = ({ progress }: { progress: number }) => {
      if (opts.onProgress && Number.isFinite(progress)) {
        opts.onProgress(Math.max(0, Math.min(100, Math.round(progress * 100))));
      }
    };

    ffmpeg.on('log', onLog);
    ffmpeg.on('progress', onProg);

    try {
      opts.onStatus?.('Reading audio file into memory…');
      await ffmpeg.writeFile(inPath, new Uint8Array(await opts.file.arrayBuffer()));

      const filters: string[] = [];
      const fade = Math.min(Math.max(0, opts.fadeOutSeconds ?? 0), opts.origDurationSeconds);
      if (fade > 0) {
        const fadeStart = Math.max(0, opts.origDurationSeconds - fade);
        filters.push(`afade=t=out:st=${fadeStart.toFixed(3)}:d=${fade.toFixed(3)}`);
      }
      filters.push(`apad=whole_dur=${opts.targetTotalSeconds.toFixed(3)}`);
      if (opts.outputFormat === 'flac') {
        filters.push('asetnsamples=n=4096:p=0');
      }

      const args: string[] = [
        '-hide_banner',
        '-i',
        inPath,
        '-vn',
        '-map',
        '0:a:0',
        '-af',
        filters.join(','),
        '-t',
        opts.targetTotalSeconds.toFixed(3),
      ];

      if (opts.outputFormat === 'mp3') {
        args.push('-acodec', 'libmp3lame', '-b:a', `${opts.bitrateKbps ?? 192}k`, '-id3v2_version', '3');
      } else if (opts.outputFormat === 'wav') {
        args.push('-acodec', opts.wavBitDepth === 24 ? 'pcm_s24le' : 'pcm_s16le');
      } else if (opts.outputFormat === 'flac') {
        args.push(
          '-acodec',
          'flac',
          '-compression_level',
          String(opts.flacCompressionLevel ?? 5),
          '-frame_size',
          '4096',
        );
      } else if (opts.outputFormat === 'm4a') {
        args.push('-acodec', 'aac', '-b:a', `${opts.bitrateKbps ?? 192}k`);
      } else {
        args.push('-acodec', 'libvorbis', '-b:a', `${opts.bitrateKbps ?? 192}k`);
      }

      args.push(outPath);

      opts.onStatus?.(`Appending silence and encoding ${fmtMeta.label}…`);
      const exitCode = await ffmpeg.exec(args);
      if (exitCode !== 0) {
        throw new Error(`Audio extension failed (code ${exitCode}). ${stderrLines.slice(-3).join(' ')}`);
      }

      const outBytes = fileDataToUint8Array(await ffmpeg.readFile(outPath));
      if (outBytes.byteLength === 0) {
        throw new Error('Audio extension produced an empty file.');
      }

      const blob = new Blob([outBytes], { type: fmtMeta.mime });
      const baseName = opts.file.name.replace(/\.[^.]+$/, '') || 'song';
      const finalName = sanitizeAudioFilename(opts.outputFilename || `${baseName}_extended`, fmtMeta.ext, `${baseName}_extended`);
      const finalDur = (await probeMediaDuration(blob, 'audio')) ?? opts.targetTotalSeconds;

      return {
        blob,
        url: URL.createObjectURL(blob),
        filename: finalName,
        format: opts.outputFormat,
        formatLabel: fmtMeta.label,
        mimeType: fmtMeta.mime,
        sizeBytes: blob.size,
        origDurationSeconds: opts.origDurationSeconds,
        addedSilenceSeconds: opts.targetTotalSeconds - opts.origDurationSeconds,
        durationSeconds: finalDur,
      };
    } finally {
      ffmpeg.off('log', onLog);
      ffmpeg.off('progress', onProg);
      await ffmpeg.deleteFile(inPath).catch(() => {});
      await ffmpeg.deleteFile(outPath).catch(() => {});
    }
  });
}
