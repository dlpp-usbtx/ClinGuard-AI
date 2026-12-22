import { useEffect, useMemo, useRef, useState } from "react";
import { SAMPLE_DIALOGUES } from "../data/sampleDialogues.js";
import { blobToWav16k } from "../utils/audio.js";
import { collectEvidence, quotesByUtterance } from "../utils/evidence.js";
import { formatTime, splitHighlight } from "../utils/text.js";

const SAMPLE_TEMPLATE_LABELS = {
  BA_01_NOI_KHOA: "Mẫu Nội khoa",
  BA_02_NHI_KHOA: "Mẫu Nhi khoa",
};

/**
 * AudioPanel — left column: record / upload audio, play back any utterance by
 * its timestamp range, show the diarized transcript with verbatim evidence
 * highlighted, and list every grounded evidence chip.
 */
export default function AudioPanel({
  utterances,
  audioUrl,
  record,
  template,
  transcribing,
  transcribeError,
  activeUtteranceId,
  onSelectUtterance,
  onLoadSample,
  onTranscribeAudio,
  onStartLive,
  onLiveChunk,
  onSpeakerChange,
}) {
  const [recording, setRecording] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [micError, setMicError] = useState(null);
  const [playingId, setPlayingId] = useState(null);

  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const streamRef = useRef(null);
  const timerRef = useRef(null);
  const audioRef = useRef(null);
  const stopAtRef = useRef(null);
  const fileInputRef = useRef(null);
  const utteranceRefs = useRef(new Map());
  const mountedRef = useRef(true);
  const segmentTimerRef = useRef(null);
  const liveRef = useRef(null);

  // Cleanup on unmount: stop microphone tracks & timers.
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (liveRef.current) liveRef.current.stopping = true;
      clearTimeout(segmentTimerRef.current);
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      try {
        const recorder = mediaRecorderRef.current;
        if (recorder && recorder.state !== "inactive") {
          recorder.onstop = null;
          recorder.stop();
        }
      } catch {
        /* ignore */
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
    };
  }, []);

  // Playback stops automatically at the end timestamp of the selected utterance.
  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;
    const handleTimeUpdate = () => {
      if (stopAtRef.current !== null && audio.currentTime >= stopAtRef.current) {
        audio.pause();
        stopAtRef.current = null;
        setPlayingId(null);
      }
    };
    const handleEnded = () => {
      stopAtRef.current = null;
      setPlayingId(null);
    };
    audio.addEventListener("timeupdate", handleTimeUpdate);
    audio.addEventListener("ended", handleEnded);
    return () => {
      audio.removeEventListener("timeupdate", handleTimeUpdate);
      audio.removeEventListener("ended", handleEnded);
    };
  }, [audioUrl]);

  // Scroll the active utterance into view when an evidence chip is clicked.
  useEffect(() => {
    if (!activeUtteranceId) return;
    const node = utteranceRefs.current.get(activeUtteranceId);
    if (node && typeof node.scrollIntoView === "function") {
      node.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [activeUtteranceId]);

  const evidence = useMemo(() => collectEvidence(record, template), [record, template]);
  const quoteMap = useMemo(() => quotesByUtterance(evidence), [evidence]);

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const startRecording = async () => {
    setMicError(null);
    if (recording || transcribing) return;
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setMicError(
        "Trình duyệt không hỗ trợ ghi âm trực tiếp. Hãy dùng nút “Tải tệp .wav”."
      );
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
      if (!mountedRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      streamRef.current = stream;
      const live = { stopping: false, index: 0, pending: Promise.resolve(), started: performance.now() };
      liveRef.current = live;
      const startSegment = () => {
        const recorder = new MediaRecorder(stream);
        const chunks = [];
        const index = ++live.index;
        const offset = (performance.now() - live.started) / 1000;
        recorder.ondataavailable = (event) => {
          if (event.data?.size) chunks.push(event.data);
        };
        recorder.onstop = () => {
          clearTimeout(segmentTimerRef.current);
          if (chunks.length) {
            const raw = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
            live.pending = live.pending.then(async () => {
              if (!mountedRef.current) return;
              try { await onLiveChunk(await blobToWav16k(raw), index, offset); }
              catch (error) { if (mountedRef.current) setMicError(`Không xử lý được đoạn âm thanh: ${error.message}`); }
            });
          }
          if (!live.stopping && mountedRef.current) {
            startSegment();
          } else {
            stopStream();
            clearInterval(timerRef.current);
            live.pending.finally(() => { if (mountedRef.current) setRecording(false); });
          }
        };
        mediaRecorderRef.current = recorder;
        recorder.start();
        segmentTimerRef.current = setTimeout(() => {
          if (recorder.state !== "inactive") recorder.stop();
        }, 12000);
      };
      onStartLive();
      startSegment();
      setRecording(true);
      setElapsedMs(0);
      const startedAt = performance.now();
      timerRef.current = setInterval(() => {
        if (mountedRef.current) setElapsedMs(performance.now() - startedAt);
      }, 250);
    } catch (error) {
      stopStream();
      setMicError(
        "Không truy cập được micro. Hãy cấp quyền micro cho trình duyệt hoặc dùng nút “Tải tệp .wav”."
      );
    }
  };

  const stopRecording = () => {
    if (liveRef.current) liveRef.current.stopping = true;
    clearTimeout(segmentTimerRef.current);
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {
        /* ignore */
      }
    }
  };

  const handleFileChange = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setMicError(null);
    if (!/\.wav$/i.test(file.name)) {
      setMicError("Chỉ hỗ trợ tệp .wav (PCM 16 kHz mono). Hãy chuyển tệp ghi âm sang WAV trước khi tải lên.");
      return;
    }
    onTranscribeAudio(file, file.name);
  };

  const handleSamplePick = (event) => {
    const id = event.target.value;
    if (!id) return;
    const dialogue = SAMPLE_DIALOGUES.find((item) => item.id === id);
    if (dialogue) onLoadSample(dialogue);
  };

  const playUtterance = (utterance) => {
    const audio = audioRef.current;
    if (!audio || !audioUrl) return;
    if (playingId === utterance.utterance_id && !audio.paused) {
      audio.pause();
      setPlayingId(null);
      stopAtRef.current = null;
      return;
    }
    stopAtRef.current = utterance.end_time;
    try {
      audio.currentTime = Math.max(0, utterance.start_time || 0);
    } catch {
      /* metadata not ready yet */
    }
    audio
      .play()
      .then(() => setPlayingId(utterance.utterance_id))
      .catch(() => {
        setPlayingId(null);
        stopAtRef.current = null;
      });
  };

  return (
    <section className="card audio-panel" aria-label="Hội thoại">
      <div className="audio-controls">
        <div className="audio-actions">
          {!recording ? (
            <button
              type="button"
              className="btn btn-record"
              onClick={startRecording}
              disabled={transcribing}
            >
              <span className="rec-dot" aria-hidden="true" /> Ghi âm hội thoại
            </button>
          ) : (
            <button type="button" className="btn btn-recording" onClick={stopRecording}>
              <span className="rec-square" aria-hidden="true" /> Dừng &amp; nhận dạng
              <span className="rec-time">{formatTime(elapsedMs / 1000)}</span>
            </button>
          )}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => fileInputRef.current?.click()}
            disabled={recording || transcribing}
          >
            Tải tệp .wav
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".wav,audio/wav,audio/x-wav"
            className="visually-hidden"
            onChange={handleFileChange}
            tabIndex={-1}
          />
          <div className="select-inline">
            <select
              className="select select-sm"
              value=""
              onChange={handleSamplePick}
              disabled={recording || transcribing}
              aria-label="Dùng hội thoại mẫu"
            >
              <option value="">Dùng hội thoại mẫu…</option>
              {SAMPLE_DIALOGUES.map((dialogue) => (
                <option key={dialogue.id} value={dialogue.id}>
                  {dialogue.title}
                </option>
              ))}
            </select>
          </div>
        </div>

        {recording && (
          <div className="rec-hint" role="status">
            <span className="rec-live-dot" aria-hidden="true" /> Đang ghi âm và nhận dạng theo từng đoạn 12 giây.
          </div>
        )}
        {transcribing && (
          <div className="inline-status" role="status">
            <span className="spinner spinner-sm" /> Đang nhận dạng giọng nói cục bộ bằng
            faster-whisper… âm thanh không rời khỏi máy này.
          </div>
        )}
        {(micError || transcribeError) && (
          <div className="inline-error" role="alert">
            ⚠ {micError || transcribeError}
          </div>
        )}
      </div>

      {audioUrl && (
        <div className="audio-player">
          <audio ref={audioRef} src={audioUrl} controls preload="metadata" />
          <span className="audio-player-hint">
            Bấm ▶ trên từng câu để phát lại đúng đoạn âm thanh theo timestamp.
          </span>
        </div>
      )}

      {utterances.length === 0 ? (
        <div className="audio-empty">
          <div className="empty-illustration" aria-hidden="true">
            <svg width="46" height="46" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <rect x="9" y="2.5" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0" />
              <path d="M12 18v3.5M8.5 21.5h7" />
            </svg>
          </div>
          <h3>Bắt đầu bằng một hội thoại</h3>
          <p>
            Ghi âm trực tiếp, tải tệp <code>.wav</code> hoặc chọn một hội thoại mẫu bên dưới. Toàn bộ
            âm thanh &amp; văn bản được xử lý nội bộ trên máy này.
          </p>
          <div className="sample-grid">
            {SAMPLE_DIALOGUES.map((dialogue) => (
              <button
                type="button"
                key={dialogue.id}
                className="sample-card"
                onClick={() => onLoadSample(dialogue)}
                disabled={recording || transcribing}
              >
                <span className="sample-title">{dialogue.title}</span>
                <span className="sample-desc">{dialogue.description}</span>
                <span className="sample-meta">
                  {dialogue.utterances.length} lượt lời •{" "}
                  {SAMPLE_TEMPLATE_LABELS[dialogue.suggested_template_id] || dialogue.suggested_template_id}
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <>
          {evidence.length > 0 && <div className="evidence-summary">
              <div className="evidence-chips">
                {evidence.map((item) => (
                  <button
                    type="button"
                    key={item.key}
                    className={`ev-chip ${item.verified ? "ev-ok" : "ev-warn"}${
                      item.utteranceId && item.utteranceId === activeUtteranceId ? " ev-active" : ""
                    }`}
                    onClick={() => item.utteranceId && onSelectUtterance(item.utteranceId)}
                    title={item.quote || "Bác sĩ nhập thủ công"}
                  >
                    <span className="ev-chip-label">
                      {item.verified ? "✓" : "⚠"} {item.label}
                    </span>
                    <span className="ev-chip-value">{item.value}</span>
                  </button>
                ))}
              </div>
          </div>}

          <div className="transcript" aria-label="Nội dung hội thoại">
            {utterances.map((utterance) => {
              const quotes = quoteMap.get(utterance.utterance_id) || [];
              const parts = splitHighlight(utterance.text, quotes);
              const isActive = activeUtteranceId === utterance.utterance_id;
              const isPlaying = playingId === utterance.utterance_id;
              const tags = evidence.filter(
                (item) => item.verified && item.utteranceId === utterance.utterance_id
              );
              const isDoctor = utterance.speaker === "BS";
              return (
                <div
                  key={utterance.utterance_id}
                  ref={(node) => {
                    if (node) utteranceRefs.current.set(utterance.utterance_id, node);
                    else utteranceRefs.current.delete(utterance.utterance_id);
                  }}
                  className={`utterance ${isDoctor ? "speaker-bs" : "speaker-bn"}${
                    isActive ? " is-active" : ""
                  }`}
                  onClick={() => onSelectUtterance(utterance.utterance_id)}
                >
                  <div className="utt-head">
                    <span className={`speaker-badge ${isDoctor ? "bs" : "bn"}`}>
                      {isDoctor ? "Bác sĩ" : "Bệnh nhân"}
                    </span>
                    <button type="button" className="speaker-change" onClick={(event) => {
                      event.stopPropagation();
                      onSpeakerChange?.(utterance.utterance_id, isDoctor ? "BN" : "BS");
                    }}>Đổi người nói</button>
                    <span className="utt-id">{utterance.utterance_id}</span>
                    <span className="utt-time">
                      {formatTime(utterance.start_time)} – {formatTime(utterance.end_time)}
                    </span>
                    <button
                      type="button"
                      className={`play-btn${isPlaying ? " is-playing" : ""}`}
                      disabled={!audioUrl}
                      title={
                        audioUrl
                          ? "Phát lại đúng đoạn âm thanh này"
                          : "Chưa có tệp âm thanh — chỉ phát lại được với bản ghi âm hoặc tệp .wav đã tải lên"
                      }
                      aria-label={`Phát lại đoạn ${utterance.utterance_id}`}
                      onClick={(event) => {
                        event.stopPropagation();
                        playUtterance(utterance);
                      }}
                    >
                      {isPlaying ? "❚❚" : "▶"}
                    </button>
                  </div>
                  <p className="utt-text">
                    {parts.map((part, index) =>
                      part.hit ? (
                        <mark key={index} className="quote-hit" title="Trích dẫn nguyên văn đã kiểm chứng">
                          {part.text}
                        </mark>
                      ) : (
                        <span key={index}>{part.text}</span>
                      )
                    )}
                  </p>
                  {tags.length > 0 && (
                    <div className="utt-tags">
                      {tags.map((tag) => (
                        <span key={tag.key} className="utt-tag">
                          ✓ {tag.label}: {tag.value}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </section>
  );
}
