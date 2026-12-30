'use client';

import React, { useState, useEffect } from 'react';
import {
  AudioConvertResult,
  BITRATE_OPTIONS,
  MAX_URL_DOWNLOAD_BYTES,
  SAMPLE_RATE_OPTIONS,
  convertMediaToAudio,
  formatBytes,
  formatTimestamp,
  validatePublicMediaUrl,
} from '@/lib/ffmpegClient';
import { Link2, Download, Info } from 'lucide-react';

interface WorkspaceProps {
  setLoading: (b: boolean) => void;
  loading: boolean;
  setError: (s: string | null) => void;
  setSuccess: (s: string | null) => void;
}

export default function LinkAudioWorkspace({ setLoading, loading, setError, setSuccess }: WorkspaceProps) {
  const [urlInput, setUrlInput] = useState('');
  const [outFormat, setOutFormat] = useState<'mp3' | 'wav' | 'flac'>('mp3');
  const [bitrate, setBitrate] = useState(192);
  const [sampleRate, setSampleRate] = useState<number | null>(44100);
  const [channels, setChannels] = useState<number | null>(2);
  const [wavDepth, setWavDepth] = useState<16 | 24>(16);
  const [flacLevel, setFlacLevel] = useState(5);
  const [normalize, setNormalize] = useState(false);
  const [customName, setCustomName] = useState('');

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<AudioConvertResult | null>(null);

  useEffect(() => {
    return () => {
      if (result?.url) URL.revokeObjectURL(result.url);
    };
  }, [result]);

  let urlError: string | null = null;
  if (urlInput.trim()) {
    try {
      validatePublicMediaUrl(urlInput);
    } catch (err: unknown) {
      urlError = err instanceof Error ? err.message : 'Invalid URL.';
    }
  }

  const handleFetchAndConvert = async () => {
    if (!urlInput.trim() || urlError) return;
    setLoading(true);
    setError(null);
    setSuccess(null);
    setProgress(0);
    setStatusMsg('Downloading public media URL…');

    try {
      const cleanUrl = validatePublicMediaUrl(urlInput);
      const response = await fetch(cleanUrl);
      if (!response.ok) {
        throw new Error(`Download failed with HTTP ${response.status}.`);
      }
      const contentLen = response.headers.get('content-length');
      if (contentLen && Number(contentLen) > MAX_URL_DOWNLOAD_BYTES) {
        throw new Error(`Remote file exceeds the ${MAX_URL_DOWNLOAD_BYTES / (1024 * 1024)} MB safety limit.`);
      }
      const ct = (response.headers.get('content-type') || '').toLowerCase();
      if (ct.startsWith('text/html')) {
        throw new Error(
          'That URL points to a web page (HTML), not a direct media file. Direct .mp4/.mp3/.wav/.webm URLs work in the browser; for YouTube/Instagram pages, use the local desktop Streamlit app (app.py) with yt-dlp.',
        );
      }

      const blob = await response.blob();
      if (blob.size > MAX_URL_DOWNLOAD_BYTES) {
        throw new Error(`Remote file exceeds the ${MAX_URL_DOWNLOAD_BYTES / (1024 * 1024)} MB safety limit.`);
      }
      const pathName = new URL(cleanUrl).pathname.split('/').pop() || 'web_media.mp4';
      const inferredName = /\.[a-z0-9]{2,5}$/i.test(pathName) ? pathName : `${pathName}.mp4`;

      const res = await convertMediaToAudio({
        input: blob,
        filename: inferredName,
        outputFormat: outFormat,
        outputFilename: customName || undefined,
        bitrateKbps: bitrate,
        sampleRate,
        channels,
        wavBitDepth: wavDepth,
        flacCompressionLevel: flacLevel,
        normalizeVolume: normalize,
        onStatus: setStatusMsg,
        onProgress: setProgress,
      });

      setResult(res);
      setSuccess(`${res.formatLabel} ready: ${res.filename} (${formatBytes(res.sizeBytes)}).`);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'URL download failed.';
      if (/failed to fetch|networkerror|cors/i.test(msg)) {
        setError(
          'This website blocked direct browser download (CORS restriction). Download the file directly first and use VideoMP3, or use the local desktop Streamlit app (app.py).',
        );
      } else {
        setError(msg);
      }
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
          <Link2 className="w-4 h-4 text-emerald-400" strokeWidth={1.5} />
          LinkAudio · Public Media URL to Audio (MP3 / WAV / FLAC)
        </h3>
        <p className="text-xs text-zinc-400 mt-0.5">
          Convert direct, public, CORS-enabled non-DRM media URLs (.mp4, .mp3, .wav, .m4a, .webm, .ogg) right in your browser.
        </p>
      </div>

      <div className="p-3.5 rounded-xl bg-[#141415] border border-white/[0.08] flex gap-2.5 text-xs text-zinc-300">
        <Info className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          Use only with content you own or have permission to download. <strong>Spotify</strong>, Apple Music, and other DRM-protected streams are not supported. For non-DRM YouTube or Instagram pages (which block browser CORS and require <code>yt-dlp</code>), run the local desktop Streamlit app (<code>app.py</code>).
        </p>
      </div>

      <div className="space-y-4 p-4 rounded-xl bg-[#141415] border border-white/[0.08]">
        <div>
          <label className="text-xs text-zinc-400 block mb-1">Direct public media URL</label>
          <input
            type="url"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="https://example.com/lecture.mp4"
            className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2.5 text-xs font-mono text-zinc-200 focus:outline-none focus:border-white/30"
          />
          {urlError && <p className="text-xs text-red-300 mt-1.5">{urlError}</p>}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="text-xs text-zinc-400 block mb-1">Output Format</label>
            <div className="grid grid-cols-3 gap-1 bg-[#19191b] p-1 rounded-lg border border-white/[0.08]">
              {(['mp3', 'wav', 'flac'] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => setOutFormat(fmt)}
                  className={`py-1.5 rounded text-xs font-mono uppercase ${
                    outFormat === fmt ? 'bg-zinc-200 text-zinc-950 font-semibold' : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  {fmt}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="text-xs text-zinc-400 block mb-1">Sample Rate</label>
            <select
              value={sampleRate === null ? 'orig' : String(sampleRate)}
              onChange={(e) => setSampleRate(e.target.value === 'orig' ? null : parseInt(e.target.value, 10))}
              className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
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
                  className={`py-1.5 rounded text-[11px] font-medium ${
                    channels === ch.val ? 'bg-zinc-200 text-zinc-950' : 'text-zinc-400 hover:text-white'
                  }`}
                >
                  {ch.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {outFormat === 'mp3' && (
          <div>
            <label className="text-xs text-zinc-400 block mb-1">MP3 Bitrate</label>
            <select
              value={bitrate}
              onChange={(e) => setBitrate(parseInt(e.target.value, 10))}
              className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
            >
              {BITRATE_OPTIONS.map((b) => (
                <option key={b} value={b}>{b} kbps</option>
              ))}
            </select>
          </div>
        )}
        {outFormat === 'wav' && (
          <div>
            <label className="text-xs text-zinc-400 block mb-1">WAV Bit Depth</label>
            <select
              value={wavDepth}
              onChange={(e) => setWavDepth(parseInt(e.target.value, 10) as 16 | 24)}
              className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
            >
              <option value={16}>16-bit PCM (CD quality)</option>
              <option value={24}>24-bit PCM (Studio)</option>
            </select>
          </div>
        )}
        {outFormat === 'flac' && (
          <div>
            <div className="flex justify-between text-xs text-zinc-400 mb-1">
              <span>FLAC Compression Level</span>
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
          </div>
        )}

        <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
          <input
            type="checkbox"
            checked={normalize}
            onChange={(e) => setNormalize(e.target.checked)}
            className="rounded bg-[#19191b] border-white/20"
          />
          Normalize loudness (EBU R128)
        </label>

        <div>
          <label className="text-xs text-zinc-400 block mb-1">Output filename (optional)</label>
          <input
            type="text"
            value={customName}
            onChange={(e) => setCustomName(e.target.value)}
            placeholder="my_audio_track"
            className="w-full bg-[#19191b] border border-white/[0.12] rounded-lg px-3 py-2 text-xs font-mono text-zinc-200"
          />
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
        onClick={handleFetchAndConvert}
        disabled={loading || !urlInput.trim() || Boolean(urlError)}
        className="w-full py-3 px-5 rounded-lg font-medium text-zinc-950 bg-zinc-100 hover:bg-white border border-white/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors text-xs flex items-center justify-center gap-2"
      >
        <Download className="w-3.5 h-3.5" />
        Fetch &amp; Convert to {outFormat.toUpperCase()}
      </button>

      {result && (
        <div className="p-4 rounded-xl bg-[#141415] border border-white/[0.08] space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs font-mono">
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
            Download {result.filename} ({formatBytes(result.sizeBytes)})
          </a>
        </div>
      )}
    </div>
  );
}
