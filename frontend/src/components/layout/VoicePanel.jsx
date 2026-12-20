import { useEffect, useRef, useState } from "react";
import useSpeechSynthesis from "../../hooks/useSpeechSynthesis";
import { useVoiceAgent } from "../../hooks/useVoiceAgent";
import { useI18n } from "../../i18n/i18nContext";
import Icon from "../ui/Icon";
import { Badge, EmptyState, Spinner } from "../ui/Primitives";

export default function VoicePanel({ open, onClose, onUseQuery }) {
  const { tx } = useI18n();
  const {
    isRecording,
    isProcessing,
    transcript,
    response,
    sources,
    error,
    ttsAudioUrl,
    toggleRecording,
  } = useVoiceAgent();
  const { isSpeaking, isTTSProcessing, speak, stop } = useSpeechSynthesis();
  const audioRef = useRef(null);
  const playedUrl = useRef(null);
  const [recordSeconds, setRecordSeconds] = useState(0);

  useEffect(() => {
    if (!isRecording) return undefined;
    const timer = setInterval(
      () => setRecordSeconds((value) => value + 1),
      1000,
    );
    return () => clearInterval(timer);
  }, [isRecording]);

  useEffect(() => {
    if (!ttsAudioUrl || playedUrl.current === ttsAudioUrl) return;
    playedUrl.current = ttsAudioUrl;
    const audio = new Audio(ttsAudioUrl);
    audioRef.current = audio;
    audio.play().catch(() => {});
    return () => {
      audio.pause();
      if (audioRef.current === audio) audioRef.current = null;
    };
  }, [ttsAudioUrl]);

  useEffect(() => {
    if (!open) {
      stop();
      audioRef.current?.pause();
    }
  }, [open, stop]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50">
      <button type="button" className="absolute inset-0 bg-black/50 backdrop-blur-[2px]" onClick={onClose} aria-label={tx("Tutup panel suara", "Close voice panel")} />
      <aside
        className="absolute right-0 top-0 flex h-full w-full max-w-md flex-col border-l shadow-2xl"
        style={{ background: "var(--surface)", borderColor: "var(--border)" }}
        aria-label={tx("Panel aksesibilitas suara", "Voice accessibility panel")}
      >
        <div className="flex items-start justify-between gap-3 border-b px-5 py-4" style={{ borderColor: "var(--border)" }}>
          <div>
            <div className="flex items-center gap-2">
              <Icon name="mic" size={17} style={{ color: "var(--accent)" }} />
              <h2 className="text-sm font-bold" style={{ color: "var(--ink)" }}>{tx("Aksesibilitas Suara", "Voice Accessibility")}</h2>
            </div>
            <p className="text-[11px] mt-1 leading-relaxed" style={{ color: "var(--muted)" }}>
              {tx(
                "Transkripsi Whisper dan sintesis suara MMS-TTS. Suara adalah fitur aksesibilitas, bukan model navigasi utama.",
                "Whisper transcription and MMS-TTS voice synthesis. Voice is an accessibility feature, not the primary navigation model.",
              )}
            </p>
          </div>
          <button type="button" className="btn btn-ghost btn-xs" onClick={onClose} aria-label={tx("Tutup", "Close")}>
            <Icon name="close" size={16} />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto scroll-thin p-5">
          <div
            className="rounded-2xl border p-5 text-center"
            style={{
              borderColor: isRecording ? "color-mix(in srgb, var(--danger) 45%, transparent)" : "var(--border)",
              background: isRecording ? "var(--danger-soft)" : "var(--surface-muted)",
            }}
          >
            <button
              type="button"
              onClick={() => {
                setRecordSeconds(0);
                toggleRecording();
              }}
              disabled={isProcessing}
              className="mx-auto flex h-20 w-20 items-center justify-center rounded-full shadow-lg transition active:scale-95 disabled:opacity-60"
              style={{
                background: isRecording ? "var(--danger)" : "var(--accent)",
                color: "white",
              }}
              aria-label={isRecording ? tx("Berhenti merekam", "Stop recording") : tx("Mulai merekam", "Start recording")}
            >
              {isProcessing ? <Spinner size={26} /> : <Icon name={isRecording ? "stop" : "mic"} size={28} />}
            </button>
            <div className="mt-3 text-xs font-semibold" style={{ color: "var(--ink)" }}>
              {isProcessing
                ? tx("Memproses audio...", "Processing audio...")
                : isRecording
                  ? tx(
                      `Merekam ${String(Math.floor(recordSeconds / 60)).padStart(2, "0")}:${String(recordSeconds % 60).padStart(2, "0")} — tekan untuk berhenti`,
                      `Recording ${String(Math.floor(recordSeconds / 60)).padStart(2, "0")}:${String(recordSeconds % 60).padStart(2, "0")} — tap to stop`,
                    )
                  : tx("Tekan untuk bertanya dengan suara", "Tap to ask by voice")}
            </div>
            <p className="mt-1 text-[10px]" style={{ color: "var(--muted)" }}>
              {tx(
                "Audio diproses oleh backend PasalVA; tidak disimpan oleh antarmuka.",
                "Audio is processed by the PasalVA backend and is not stored by the interface.",
              )}
              {isRecording && tx(" Rekaman panjang ditangani dengan chunking Whisper.", " Long recordings are handled with Whisper chunking.")}
            </p>
          </div>

          {error && (
            <div className="rounded-xl border p-3 text-xs" style={{ background: "var(--danger-soft)", borderColor: "color-mix(in srgb, var(--danger) 30%, transparent)", color: "var(--danger)" }}>
              {error}
            </div>
          )}

          {transcript && (
            <div>
              <div className="label">{tx("Transkripsi", "Transcription")}</div>
              <div className="rounded-xl border p-3 text-xs leading-relaxed" style={{ borderColor: "var(--border)", background: "var(--surface-muted)", color: "var(--ink-soft)" }}>
                {transcript}
              </div>
            </div>
          )}

          {response && (
            <div>
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <div className="label mb-0">{tx("Jawaban suara", "Voice response")}</div>
                <Badge tone="info">Legacy chat</Badge>
              </div>
              <div className="rounded-xl border p-3 text-xs leading-relaxed whitespace-pre-wrap" style={{ borderColor: "var(--border)", color: "var(--ink-soft)" }}>
                {response}
              </div>
              {sources?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {sources.slice(0, 4).map((source, index) => (
                    <span key={index} className="chip text-[10px]">{source.title || source.citation}</span>
                  ))}
                </div>
              )}
            </div>
          )}

          {!transcript && !response && !isProcessing && (
            <EmptyState
              icon="mic"
              title={tx("Belum ada percakapan suara", "No voice conversation yet")}
              description={tx(
                "Rekam pertanyaan singkat. Untuk analisis lengkap dengan bukti dan validasi sitasi, lanjutkan pertanyaan di Riset Hukum.",
                "Record a short question. For full analysis with evidence and citation validation, continue in Legal Research.",
              )}
            />
          )}
        </div>

        <div className="border-t p-4" style={{ borderColor: "var(--border)" }}>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-primary btn-xs flex-1"
              disabled={!transcript}
              onClick={() => {
                onUseQuery?.(transcript);
                onClose?.();
              }}
            >
              <Icon name="research" size={14} />
              {tx("Lanjutkan di Riset", "Continue in Research")}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-xs"
              disabled={!response || isTTSProcessing}
              onClick={() => (isSpeaking ? stop() : speak(response))}
            >
              <Icon name={isSpeaking ? "stop" : "volume"} size={14} />
              {isSpeaking ? tx("Berhenti", "Stop") : tx("Putar", "Play")}
            </button>
          </div>
          <p className="mt-2 text-[9px] leading-relaxed text-center" style={{ color: "var(--muted)" }}>
            {tx(
              "Transkripsi dapat salah. Verifikasi istilah hukum dan nomor pasal sebelum digunakan.",
              "Transcriptions may contain errors. Verify legal terms and article numbers before relying on them.",
            )}
          </p>
        </div>
      </aside>
    </div>
  );
}