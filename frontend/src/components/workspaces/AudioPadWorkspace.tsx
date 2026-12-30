'use client';

import React, { useState, useEffect } from 'react';
import FileDropZone from '../FileDropZone';
import {
  AUDIO_FORMAT_META,
  AudioOutputFormat,
  BITRATE_OPTIONS,
  ExtendAudioResult,
  SUPPORTED_AUDIO_EXTS,
  extendAudioWithSilence,
  formatBytes,
  formatTimestamp,
  normalizeAudioFormat,
  parseTimestamp,
  probeMediaDuration,
  sanitizeAudioFilename,
} from '@/lib/ffmpegClient';
import { Timer, Download } from 'lucide-react';

interface WorkspaceProps {
  setLoading: (b: boolean) => void;
  loading: boolean;
  setError: (s: string | null) => void;
  setSuccess: (s: string | null) => void;
}

export default function AudioPadWorkspace({ setLoading, loading, setError, setSuccess }: WorkspaceProps) {
  const [file, setFile] = useState<File | null>(null);
  const [srcUrl, setSrcUrl] = useState<string | null>(null);
  const [origDuration, setOrigDuration] = useState<number | null>(null);
  const [showPreview, setShowPreview] = useState(false);

  const [mode, setMode] = useState<'target' | 'extra'>('target');
  const [targetStr, setTargetStr] = useState('04:00');
  const [extraStr, setExtraStr] = useState('00:30');
  const [fadeEnabled, setFadeEnabled] = useState(false);
  const [fadeSec, setFadeSec] = useState(3);
  const [outFormat, setOutFormat] = useState<'ORIGINAL' | AudioOutputFormat>('ORIGINAL');
  const [bitrate, setBitrate] = useState(192);
  const [wavDepth, setWavDepth] = useState<16 | 24>(16);
  const [flacLevel, setFlacLevel] = useState(5);
  const [outName, setOutName] = useState('');

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<ExtendAudioResult | null>(null);

  useEffect(() => {
    return () => {
      if (srcUrl) URL.revokeObjectURL(srcUrl);
      if (result?.url) URL.revokeObjectURL(result.url);
    };
  }, [srcUrl, result]);

  const baseName = file ? file.name.replace(/\.[^.]+$/, '') : 'song';
  const defaultFmt = file ? normalizeAudioFormat(file.name.split('.').pop()) : 'mp3';
  const effectiveFmt: AudioOutputFormat = outFormat === 'ORIGINAL' ? defaultFmt : outFormat;
  const effectiveFilename = sanitizeAudioFilename(
    outName || `${baseName}_extended`,
    AUDIO_FORMAT_META[effectiveFmt].ext,
    `${baseName}_extended`,
  );

  let previewTotal: number | null = null;
  let previewAdded: number | null = null;
  let durationErr: string | null = null;
  if (origDuration !== null) {
    try {
      if (mode === 'target') {
        const t = parseTimestamp(targetStr);
        if (t <= origDuration) {
          durationErr = `Target length (${formatTimestamp(t)}) must be longer than original (${formatTimestamp(origDuration)}).`;
        } else {
          previewTotal = t;
          previewAdded = t - origDuration;
        }
      } else {
        const e = parseTimestamp(extraStr);
        if (e <= 0) {
          durationErr = 'Silence duration must be greater than 0 seconds.';
        } else {
          previewAdded = e;
          previewTotal = origDuration + e;
        }
      }
    } catch (err: unknown) {
      durationErr = err instanceof Error ? err.message : 'Invalid duration.';
    }
  }

  const handleFile = async (files: File[]) => {
    const f = files[0];
    if (!f) return;
    setError(null);
    setSuccess(null);
    setResult(null);
    setFile(f);
    setSrcUrl(URL.createObjectURL(f));
    const base = f.name.replace(/\.[^.]+$/, '');
    setOutName(`${base}_extended`);
    const dur = await probeMediaDuration(f, 'audio');
    setOrigDuration(dur);
    if (dur !== null) {
      setTargetStr(formatTimestamp(dur + 60));
      setExtraStr('00:30');
    } else {
      setError('Could not read the audio track duration in this browser.');
    }
  };

  const applyQuickAdd = (sec: number) => {
    if (origDuration !== null) setTargetStr(formatTimestamp(origDuration + sec));
    setExtraStr(formatTimestamp(sec));
  };

  const handleExtend = async () => {
    if (!file || origDuration === null || previewTotal === null) return;
    setLoading(true);
    setError(null);
    setSuccess(null);
    setProgress(0);
    setStatusMsg('Preparing FFmpeg…');
    try {
      const res = await extendAudioWithSilence({
        file,
        origDurationSeconds: origDuration,
        targetTotalSeconds: previewTotal,
        outputFormat: effectiveFmt,
        outputFilename: effectiveFilename,
        bitrateKbps: bitrate,
        wavBitDepth: wavDepth,
        flacCompressionLevel: flacLevel,
        fadeOutSeconds: fadeEnabled ? fadeSec : 0,
        onStatus: setStatusMsg,
        onProgress: setProgress,
      });
      setResult(res);
      setSuccess(`Extended to ${formatTimestamp(res.durationSeconds)} (+${formatTimestamp(res.addedSilenceSeconds)} silence).`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Audio extension failed.');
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
          <Timer className="w-4 h-4 text-emerald-400" strokeWidth={1.5} />
          AudioPad · Extend Song with Silence
        </h3>
        <p className="text-xs text-zinc-400 mt-0.5">
          Append clean blank silence at the end of any song to reach a target length, locally in your browser.
        </p>
      </div>

      {!file ? (
        <FileDropZone
          accept={SUPPORTED_AUDIO_EXTS.map((e) => `.${e}`).join(',')}
          label="Drop an audio track (MP3, WAV, FLAC, M4A, OGG) to extend"
          onFiles={handleFile}
        />
      ) : (
        <>
          <div className="p-3.5 rounded-xl bg-[#141415] border border-white/[0.08] space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs font-mono flex-1">
                <div className="truncate">
                  <span className="text-[10px] text-zinc-500 block uppercase">File</span>
                  <span className="text-zinc-200 truncate block">{file.name}</span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 block uppercase">Original Length</span>
                  <span className="text-emerald-400 tabular-nums">
                    {origDuration !== null ? formatTimestamp(origDuration) : '—'}
                  </span>
                </div>
                <div>
                  <span className="text-[10px] text-zinc-500 block uppercase">Size</span>
                  <span className="text-white tabular-nums">{formatBytes(file.size)}</span>
                </div>
              </div>
              <button
                onClick={() => {
                  setFile(null);
                  setSrcUrl(null);
                  setOrigDuration(null);
                  setResult(null);
                  setShowPreview(false);
                }}
                className="text-xs text-zinc-500 hover:text-white"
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
              Preview original track
            </label>
            {showPreview && srcUrl && <audio controls src={srcUrl} className="w-full rounded" />}
          </div>

          <div className="space-y-4 p-4 rounded-xl bg-[#141415] border border-white/[0.08]">
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setMode('target')}
                className={`py-2 rounded-lg text-xs font-medium border ${
                  mode === 'target' ? 'bg-zinc-200 text-zinc-950 border-white' : 'bg-[#19191b] border-white/[0.08] text-zinc-400'
                }`}
              >
                Set target total length
              </button>
              <button
                type="button"
                onClick={() => setMode('extra')}
                className={`py-2 rounded-lg text-xs font-medium border ${
                  mode === 'extra' ? 'bg-zinc-200 text-zinc-950 border-white' : 'bg-[#19191b] border-white/[0.08] text-zinc-400'
                }`}
              >
                Add silence duration
              </button>
            </div>

            <div>
              <span className="text-[11px] font-mono uppercase text-zinc-400 block mb-1.5">Quick Add Silence</span>
              <div className="grid grid-cols-5 gap-2">
                {[
                  { label: '+15s', sec: 15 },
                  { label: '+30s', sec: 30 },
                  { label: '+1 min', sec: 60 },
                  { label: '+2 min', sec: 120 },
                  { label: '+5 min', sec: 300 },
                ].map((q) => (
                  <button
                    key={q.sec}
                    type="button"
                    onClick={() => applyQuickAdd(q.sec)}
                    className="py-1.5 rounded-lg bg-[#19191b] hover:bg-[#232325] border border-white/[0.08] text-xs font-mono text-zinc-200"
                  >
                    {q.label}
                  </button>
                ))}
              </div>
            </div>

            {mode === 'target' ? (
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Target total length (MM:SS or HH:MM:SS)</label>
                <input
                  type="text"
                  value={targetStr}
                  onChange={(e) => setTargetStr(e.target.value)}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
                />
              </div>
            ) : (
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Blank silence to add (MM:SS or HH:MM:SS)</label>
                <input
                  type="text"
                  value={extraStr}
                  onChange={(e) => setExtraStr(e.target.value)}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
                />
              </div>
            )}

            {durationErr ? (
              <p className="text-xs text-red-300 font-mono">{durationErr}</p>
            ) : (
              origDuration !== null &&
              previewAdded !== null &&
              previewTotal !== null && (
                <div className="p-2.5 rounded-lg bg-emerald-950/30 border border-emerald-500/20 text-xs font-mono text-emerald-200">
                  Original: <strong>{formatTimestamp(origDuration)}</strong> + Silence:{' '}
                  <strong>{formatTimestamp(previewAdded)}</strong> = Final:{' '}
                  <strong>{formatTimestamp(previewTotal)}</strong>
                </div>
              )
            )}

            <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={fadeEnabled}
                onChange={(e) => setFadeEnabled(e.target.checked)}
                className="rounded bg-[#19191b] border-white/20"
              />
              Add gentle fade-out before silence starts
            </label>
            {fadeEnabled && (
              <div>
                <div className="flex justify-between text-xs text-zinc-400 mb-1">
                  <span>Fade-out duration</span>
                  <span className="font-mono text-zinc-200">{fadeSec.toFixed(1)}s</span>
                </div>
                <input
                  type="range"
                  min={0.5}
                  max={Math.min(15, Math.max(1, origDuration ?? 5))}
                  step={0.5}
                  value={fadeSec}
                  onChange={(e) => setFadeSec(parseFloat(e.target.value))}
                  className="w-full accent-emerald-400 cursor-pointer"
                />
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Output Format</label>
                <select
                  value={outFormat}
                  onChange={(e) => setOutFormat(e.target.value as 'ORIGINAL' | AudioOutputFormat)}
                  className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs text-zinc-200"
                >
                  <option value="ORIGINAL">Keep original ({defaultFmt.toUpperCase()})</option>
                  {Object.entries(AUDIO_FORMAT_META).map(([k, v]) => (
                    <option key={k} value={k}>{v.label}</option>
                  ))}
                </select>
              </div>
              <div>
                {(effectiveFmt === 'mp3' || effectiveFmt === 'm4a' || effectiveFmt === 'ogg') && (
                  <>
                    <label className="text-xs text-zinc-400 block mb-1">Bitrate</label>
                    <select
                      value={bitrate}
                      onChange={(e) => setBitrate(parseInt(e.target.value, 10))}
                      className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
                    >
                      {BITRATE_OPTIONS.map((b) => (
                        <option key={b} value={b}>{b} kbps</option>
                      ))}
                    </select>
                  </>
                )}
                {effectiveFmt === 'wav' && (
                  <>
                    <label className="text-xs text-zinc-400 block mb-1">WAV Bit Depth</label>
                    <select
                      value={wavDepth}
                      onChange={(e) => setWavDepth(parseInt(e.target.value, 10) as 16 | 24)}
                      className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
                    >
                      <option value={16}>16-bit PCM</option>
                      <option value={24}>24-bit PCM</option>
                    </select>
                  </>
                )}
                {effectiveFmt === 'flac' && (
                  <>
                    <div className="flex justify-between text-xs text-zinc-400 mb-1">
                      <span>FLAC Level</span>
                      <span className="font-mono text-zinc-200">{flacLevel}</span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={12}
                      value={flacLevel}
                      onChange={(e) => setFlacLevel(parseInt(e.target.value, 10))}
                      className="w-full accent-emerald-400 cursor-pointer"
                    />
                  </>
                )}
              </div>
            </div>

            <div>
              <label className="text-xs text-zinc-400 block mb-1">Output filename</label>
              <input
                type="text"
                value={outName}
                onChange={(e) => setOutName(e.target.value)}
                className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
              />
              <span className="text-[11px] font-mono text-zinc-500 mt-1 block">Downloads as: {effectiveFilename}</span>
            </div>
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

          <button
            onClick={handleExtend}
            disabled={loading || origDuration === null || previewTotal === null || Boolean(durationErr)}
            className="w-full py-3 px-5 rounded-lg font-medium text-zinc-950 bg-zinc-100 hover:bg-white border border-white/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors text-xs flex items-center justify-center gap-2"
          >
            <Timer className="w-3.5 h-3.5" />
            {previewTotal !== null ? `Extend song to ${formatTimestamp(previewTotal)}` : 'Extend song with silence'}
          </button>

          {result && (
            <div className="p-4 rounded-xl bg-[#141415] border border-white/[0.08] space-y-3">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Original</span>
                  <span className="text-white tabular-nums">{formatTimestamp(result.origDurationSeconds)}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Silence Added</span>
                  <span className="text-emerald-400 tabular-nums">+{formatTimestamp(result.addedSilenceSeconds)}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Final Length</span>
                  <span className="text-white tabular-nums">{formatTimestamp(result.durationSeconds)}</span>
                </div>
                <div className="p-2.5 rounded-lg bg-[#19191b] border border-white/[0.06]">
                  <span className="text-[10px] text-zinc-500 block uppercase">Size</span>
                  <span className="text-zinc-200 tabular-nums">{formatBytes(result.sizeBytes)}</span>
                </div>
              </div>
              <audio controls src={result.url} className="w-full rounded" />
              <a
                href={result.url}
                download={result.filename}
                className="w-full py-2.5 px-4 rounded-lg bg-zinc-100 hover:bg-white text-zinc-950 font-medium text-xs flex items-center justify-center gap-2 transition-colors"
              >
                <Download className="w-3.5 h-3.5" />
                Download {result.filename} ({formatTimestamp(result.durationSeconds)} · {formatBytes(result.sizeBytes)})
              </a>
            </div>
          )}
        </>
      )}
    </div>
  );
}
