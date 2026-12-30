'use client';

import React, { useState, useEffect } from 'react';
import FileDropZone from '../FileDropZone';
import {
  AudioConvertResult,
  BITRATE_OPTIONS,
  SAMPLE_RATE_OPTIONS,
  SUPPORTED_VIDEO_EXTS,
  convertMediaToAudio,
  formatBytes,
  formatTimestamp,
  parseTimestamp,
  probeMediaDuration,
  sanitizeAudioFilename,
} from '@/lib/ffmpegClient';
import { Clapperboard, Download, FileAudio, X } from 'lucide-react';

interface WorkspaceProps {
  setLoading: (b: boolean) => void;
  loading: boolean;
  setError: (s: string | null) => void;
  setSuccess: (s: string | null) => void;
}

export default function VideoMP3Workspace({ setLoading, loading, setError, setSuccess }: WorkspaceProps) {
  const [file, setFile] = useState<File | null>(null);
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number | null>(null);
  const [showPreview, setShowPreview] = useState(false);

  const [outName, setOutName] = useState('');
  const [bitrate, setBitrate] = useState(192);
  const [sampleRate, setSampleRate] = useState<number | null>(44100);
  const [channels, setChannels] = useState<number | null>(2);
  const [normalize, setNormalize] = useState(false);
  const [trimEnabled, setTrimEnabled] = useState(false);
  const [startStr, setStartStr] = useState('00:00');
  const [endStr, setEndStr] = useState('');
  const [id3Title, setId3Title] = useState('');
  const [id3Artist, setId3Artist] = useState('');
  const [id3Album, setId3Album] = useState('');

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [progress, setProgress] = useState<number>(0);
  const [result, setResult] = useState<AudioConvertResult | null>(null);

  // WAV / FLAC modal dialog state
  const [dialogOpen, setDialogOpen] = useState(false);
  const [dlgFormat, setDlgFormat] = useState<'wav' | 'flac'>('wav');
  const [dlgWavDepth, setDlgWavDepth] = useState<16 | 24>(16);
  const [dlgFlacLevel, setDlgFlacLevel] = useState(5);
  const [dlgName, setDlgName] = useState('');

  useEffect(() => {
    return () => {
      if (videoUrl) URL.revokeObjectURL(videoUrl);
      if (result?.url) URL.revokeObjectURL(result.url);
    };
  }, [videoUrl, result]);

  const baseName = file ? file.name.replace(/\.[^.]+$/, '') : 'audio';
  const effectiveMp3Name = sanitizeAudioFilename(outName || `${baseName}_audio`, 'mp3', `${baseName}_audio`);

  const handleFile = async (files: File[]) => {
    const f = files[0];
    if (!f) return;
    setError(null);
    setSuccess(null);
    setResult(null);
    setFile(f);
    const url = URL.createObjectURL(f);
    setVideoUrl(url);
    const base = f.name.replace(/\.[^.]+$/, '');
    setOutName(`${base}_audio`);
    setId3Title(base);
    setDlgName(`${base}_audio`);
    const dur = await probeMediaDuration(f, 'video');
    setDuration(dur);
    if (dur !== null) setEndStr(formatTimestamp(dur));
  };

  const getTrimBounds = (): { start: number | null; end: number | null } => {
    if (!trimEnabled) return { start: null, end: null };
    const start = startStr.trim() ? parseTimestamp(startStr) : 0;
    const end = endStr.trim() ? parseTimestamp(endStr) : null;
    if (end !== null && end <= start) throw new Error('End time must be greater than start time.');
    if (duration !== null && start >= duration) {
      throw new Error(`Start time must be earlier than ${formatTimestamp(duration)}.`);
    }
    return { start, end };
  };

  const runConversion = async (fmt: 'mp3' | 'wav' | 'flac', customName?: string) => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setSuccess(null);
    setProgress(0);
    setStatusMsg('Preparing FFmpeg…');
    try {
      const { start, end } = getTrimBounds();
      const res = await convertMediaToAudio({
        input: file,
        filename: file.name,
        outputFormat: fmt,
        outputFilename: customName || (fmt === 'mp3' ? effectiveMp3Name : dlgName || `${baseName}_audio`),
        bitrateKbps: bitrate,
        sampleRate,
        channels,
        wavBitDepth: dlgWavDepth,
        flacCompressionLevel: dlgFlacLevel,
        startTime: start,
        endTime: end,
        normalizeVolume: normalize,
        id3Title: id3Title || undefined,
        id3Artist: id3Artist || undefined,
        id3Album: id3Album || undefined,
        onStatus: setStatusMsg,
        onProgress: setProgress,
      });
      setResult(res);
      setDialogOpen(false);
      setSuccess(`${res.formatLabel} ready: ${res.filename} (${formatBytes(res.sizeBytes)}).`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `${fmt.toUpperCase()} conversion failed.`);
    } finally {
      setLoading(false);
      setStatusMsg(null);
      setProgress(0);
    }
  };

  return (
    <div className="space-y-6">
      <div className="border-b border-white/[0.08] pb-4">
        <h3 className="text-base font-medium text-white flex items-center gap-2">
          <Clapperboard className="w-4 h-4 text-emerald-400" strokeWidth={1.5} />
          VideoMP3 · Video to Audio Converter (MP3 / WAV / FLAC)
        </h3>
        <p className="text-xs text-zinc-400 mt-0.5">
          Extract audio from MP4, MOV, MKV, AVI, or WEBM into MP3 — or open the lossless dialog for WAV or FLAC — 100% locally in your browser.
        </p>
      </div>

      {!file ? (
        <FileDropZone
          accept={SUPPORTED_VIDEO_EXTS.map((e) => `.${e}`).join(',')}
          label="Drop a video file (MP4, MOV, MKV, AVI, WEBM) to extract audio"
          onFiles={handleFile}
        />
      ) : (
        <>
          <div className="p-3.5 rounded-xl bg-[#141415] border border-white/[0.08] space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs font-mono flex-1">
                <div className="truncate">
                  <span className="text-[10px] text-zinc-500 block uppercase">Source File</span>
                  <span className="text-zinc-200 truncate block">{file.name}</span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 block uppercase">Video Size</span>
                  <span className="text-white tabular-nums">{formatBytes(file.size)}</span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 block uppercase">Duration</span>
                  <span className="text-emerald-400 tabular-nums">
                    {duration !== null ? formatTimestamp(duration) : 'Detecting on encode'}
                  </span>
                </div>
              </div>
              <button
                onClick={() => {
                  setFile(null);
                  setVideoUrl(null);
                  setDuration(null);
                  setResult(null);
                  setShowPreview(false);
                }}
                className="text-xs text-zinc-500 hover:text-white transition-colors"
              >
                Change
              </button>
            </div>

            <label className="inline-flex items-center gap-2 text-xs text-zinc-400 cursor-pointer">
              <input
                type="checkbox"
                checked={showPreview}
                onChange={(e) => setShowPreview(e.target.checked)}
                className="rounded bg-[#19191b] border-white/20"
              />
              Preview source video
            </label>
            {showPreview && videoUrl && (
              <video controls src={videoUrl} className="w-full max-h-64 rounded-lg border border-white/[0.08] bg-black" />
            )}
          </div>

          <div className="space-y-4 p-4 rounded-xl bg-[#141415] border border-white/[0.08]">
            <div>
              <label className="text-xs text-zinc-400 block mb-1">Output filename</label>
              <input
                type="text"
                value={outName}
                onChange={(e) => setOutName(e.target.value)}
                className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
              />
              <span className="text-[11px] font-mono text-zinc-500 mt-1 block">Downloads as: {effectiveMp3Name}</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <div className="flex justify-between text-xs text-zinc-400 mb-1">
                  <span>MP3 Bitrate</span>
                  <span className="font-mono text-zinc-200">{bitrate} kbps</span>
                </div>
                <select
                  value={bitrate}
                  onChange={(e) => setBitrate(parseInt(e.target.value, 10))}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
                >
                  {BITRATE_OPTIONS.map((b) => (
                    <option key={b} value={b}>{b} kbps</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-zinc-400 block mb-1">Sample Rate</label>
                <select
                  value={sampleRate === null ? 'orig' : String(sampleRate)}
                  onChange={(e) => setSampleRate(e.target.value === 'orig' ? null : parseInt(e.target.value, 10))}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
                >
                  <option value="orig">Keep original</option>
                  {SAMPLE_RATE_OPTIONS.map((sr) => (
                    <option key={sr} value={String(sr)}>{sr.toLocaleString()} Hz</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-xs text-zinc-400 block mb-1">Channels</label>
                <div className="grid grid-cols-3 gap-1 bg-[#19191b] p-1 rounded-lg border border-white/[0.08]">
                  {[
                    { label: 'Stereo', val: 2 },
                    { label: 'Mono', val: 1 },
                    { label: 'Original', val: null },
                  ].map((ch) => (
                    <button
                      key={ch.label}
                      type="button"
                      onClick={() => setChannels(ch.val)}
                      className={`py-1.5 rounded text-[11px] font-medium transition-colors ${
                        channels === ch.val ? 'bg-zinc-200 text-zinc-950' : 'text-zinc-400 hover:text-white'
                      }`}
                    >
                      {ch.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap gap-5">
              <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={normalize}
                  onChange={(e) => setNormalize(e.target.checked)}
                  className="rounded bg-[#19191b] border-white/20"
                />
                Normalize loudness (EBU R128)
              </label>
              <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={trimEnabled}
                  onChange={(e) => setTrimEnabled(e.target.checked)}
                  className="rounded bg-[#19191b] border-white/20"
                />
                Trim audio segment
              </label>
            </div>

            {trimEnabled && (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs text-zinc-400 block mb-1">Start (MM:SS)</label>
                  <input
                    type="text"
                    value={startStr}
                    onChange={(e) => setStartStr(e.target.value)}
                    placeholder="00:00"
                    className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
                  />
                </div>
                <div>
                  <label className="text-xs text-zinc-400 block mb-1">End (MM:SS, optional)</label>
                  <input
                    type="text"
                    value={endStr}
                    onChange={(e) => setEndStr(e.target.value)}
                    placeholder={duration !== null ? formatTimestamp(duration) : '02:30'}
                    className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
                  />
                </div>
              </div>
            )}

            <details className="pt-1">
              <summary className="text-xs text-zinc-400 cursor-pointer hover:text-zinc-200">
                Optional MP3 / audio tags (Title, Artist, Album)
              </summary>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-3">
                <input
                  type="text"
                  value={id3Title}
                  onChange={(e) => setId3Title(e.target.value)}
                  placeholder="Title"
                  className="bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200"
                />
                <input
                  type="text"
                  value={id3Artist}
                  onChange={(e) => setId3Artist(e.target.value)}
                  placeholder="Artist"
                  className="bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200"
                />
                <input
                  type="text"
                  value={id3Album}
                  onChange={(e) => setId3Album(e.target.value)}
                  placeholder="Album"
                  className="bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200"
                />
              </div>
            </details>
          </div>

          {statusMsg && (
            <div className="p-3 rounded-lg bg-[#141415] border border-white/[0.08] space-y-1.5 text-xs font-mono text-zinc-300">
              <div className="flex justify-between">
                <span>{statusMsg}</span>
                {progress > 0 && <span className="text-emerald-400">{progress}%</span>}
              </div>
              <div className="w-full h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                <div className="h-full bg-emerald-400 transition-all" style={{ width: `${Math.max(4, progress)}%` }} />
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-[2fr_1fr] gap-3">
            <button
              onClick={() => runConversion('mp3')}
              disabled={loading}
              className="w-full py-3 px-5 rounded-lg font-medium text-zinc-950 bg-zinc-100 hover:bg-white border border-white/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors text-xs flex items-center justify-center gap-2"
            >
              <Clapperboard className="w-3.5 h-3.5" />
              Extract audio to MP3
            </button>
            <button
              type="button"
              onClick={() => {
                setDlgName(outName || `${baseName}_audio`);
                setDialogOpen(true);
              }}
              disabled={loading}
              className="w-full py-3 px-4 rounded-lg font-medium text-zinc-100 bg-[#232325] hover:bg-[#2b2b2f] border border-white/10 disabled:opacity-40 transition-colors text-xs flex items-center justify-center gap-2"
            >
              <FileAudio className="w-3.5 h-3.5 text-emerald-400" />
              Convert to WAV or FLAC...
            </button>
          </div>

          {result && (
            <div className="p-4 rounded-xl bg-[#141415] border border-white/[0.08] space-y-3">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">{result.formatLabel} Size</span>
                  <span className="text-white tabular-nums">{formatBytes(result.sizeBytes)}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Duration</span>
                  <span className="text-white tabular-nums">
                    {result.durationSeconds !== null ? formatTimestamp(result.durationSeconds) : '—'}
                  </span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Encoding</span>
                  <span className="text-emerald-400">{result.qualitySummary}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Size Change</span>
                  <span className="text-zinc-200 tabular-nums">
                    {result.reductionPercent >= 0 ? `-${result.reductionPercent}%` : `+${Math.abs(result.reductionPercent)}%`} vs video
                  </span>
                </div>
              </div>

              <audio controls src={result.url} className="w-full rounded" />

              <div className="grid grid-cols-1 md:grid-cols-[2fr_1fr] gap-3">
                <a
                  href={result.url}
                  download={result.filename}
                  className="py-2.5 px-4 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 font-medium text-xs flex items-center justify-center gap-2 transition-colors"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download {result.filename} ({formatBytes(result.sizeBytes)})
                </a>
                <button
                  type="button"
                  onClick={() => {
                    setDlgName(outName || `${baseName}_audio`);
                    setDialogOpen(true);
                  }}
                  disabled={loading}
                  className="py-2.5 px-4 rounded-lg bg-[#232325] hover:bg-[#2b2b2f] border border-white/10 text-zinc-100 font-medium text-xs flex items-center justify-center gap-2 transition-colors"
                >
                  <FileAudio className="w-3.5 h-3.5 text-emerald-400" />
                  Also WAV / FLAC...
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {/* Lossless WAV / FLAC Modal Dialog */}
      {dialogOpen && file && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-[#19191b] border border-white/15 p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <FileAudio className="w-4 h-4 text-emerald-400" />
                Convert to WAV or FLAC
              </h4>
              <button onClick={() => setDialogOpen(false)} className="text-zinc-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-zinc-400">
              Choose a lossless output format. Inherits your sample rate, channels, trim range, normalization, and tags.
            </p>

            <div className="grid grid-cols-2 gap-2">
              {[
                { id: 'wav' as const, title: 'WAV', sub: 'Uncompressed PCM' },
                { id: 'flac' as const, title: 'FLAC', sub: 'Lossless compressed' },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setDlgFormat(opt.id)}
                  className={`p-3 rounded-xl border text-left transition-colors ${
                    dlgFormat === opt.id
                      ? 'bg-emerald-500/15 border-emerald-500/50 text-white'
                      : 'bg-[#141415] border-white/[0.08] text-zinc-400 hover:text-white'
                  }`}
                >
                  <div className="text-xs font-semibold">{opt.title}</div>
                  <div className="text-[11px] font-mono text-zinc-400">{opt.sub}</div>
                </button>
              ))}
            </div>

            {dlgFormat === 'wav' ? (
              <div>
                <label className="text-xs text-zinc-400 block mb-1.5">WAV Bit Depth</label>
                <div className="grid grid-cols-2 gap-2">
                  {[16, 24].map((d) => (
                    <button
                      key={d}
                      type="button"
                      onClick={() => setDlgWavDepth(d as 16 | 24)}
                      className={`py-2 rounded-lg text-xs font-mono border ${
                        dlgWavDepth === d
                          ? 'bg-zinc-200 text-zinc-950 border-white font-semibold'
                          : 'bg-[#141415] border-white/[0.08] text-zinc-300'
                      }`}
                    >
                      {d}-bit PCM
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div>
                <div className="flex justify-between text-xs text-zinc-400 mb-1">
                  <span>FLAC Compression Level</span>
                  <span className="font-mono text-zinc-200">{dlgFlacLevel}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={12}
                  value={dlgFlacLevel}
                  onChange={(e) => setDlgFlacLevel(parseInt(e.target.value, 10))}
                  className="w-full accent-emerald-400 cursor-pointer"
                />
                <div className="flex justify-between text-[10px] font-mono text-zinc-500">
                  <span>0 (Fastest)</span>
                  <span>5 (Balanced)</span>
                  <span>12 (Smallest)</span>
                </div>
              </div>
            )}

            <div>
              <label className="text-xs text-zinc-400 block mb-1">Output filename</label>
              <input
                type="text"
                value={dlgName}
                onChange={(e) => setDlgName(e.target.value)}
                className="w-full bg-[#141415] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
              />
              <span className="text-[11px] font-mono text-zinc-500 mt-1 block">
                Downloads as: {sanitizeAudioFilename(dlgName || `${baseName}_audio`, dlgFormat, `${baseName}_audio`)}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-2">
              <button
                type="button"
                onClick={() => setDialogOpen(false)}
                className="py-2.5 rounded-lg bg-[#232325] hover:bg-[#2b2b2f] border border-white/10 text-xs text-zinc-200"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => runConversion(dlgFormat, dlgName)}
                className="py-2.5 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 font-semibold text-xs disabled:opacity-40"
              >
                Convert to {dlgFormat.toUpperCase()}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
