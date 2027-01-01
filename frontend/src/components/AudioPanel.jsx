import { useEffect, useMemo, useRef, useState } from "react";
import { blobToWav16k } from "../utils/audio.js";
import { collectEvidence, quotesByUtterance } from "../utils/evidence.js";
import { formatTime, splitHighlight } from "../utils/text.js";

/**
 * AudioPanel — left column: record / upload audio, play back any utterance by
 * its timestamp range, show the timestamped transcript with verbatim evidence
 * highlighted, and list every grounded evidence chip.
 */
export default function AudioPanel({
  utterances,
  audioUrl,
  record,
  template,
  transcribing,
  transcribeError,
  transcribeWarning,
  activeUtteranceId,
  onSelectUtterance,
  onDeleteUtterance,
  onTranscribeAudio,
  onStartLive,
  onSpeakerChange,
}) {
  const [recording, setRecording] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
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

  // Cleanup on unmount: stop microphone tracks & timers.
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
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
  const speakerGroups = useMemo(() => {
    const groups = new Map();
    for (const utterance of utterances) {
      if (utterance.speaker_id && !groups.has(utterance.speaker_id)) {
        groups.set(utterance.speaker_id, utterance);
      }
    }
    return [...groups.entries()].map(([speakerId, utterance]) => ({ speakerId, utterance }));
  }, [utterances]);
  const hasUnassignedSpeaker = utterances.some(
    (utterance) => !utterance.speaker && !utterance.speaker_id
  );

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const startRecording = async () => {
    setMicError(null);
    if (recording || finalizing || transcribing) return;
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
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (event) => {
        if (event.data?.size) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        mediaRecorderRef.current = null;
        stopStream();
        if (!mountedRef.current) return;
        const chunks = chunksRef.current;
        chunksRef.current = [];
        if (!chunks.length) {
          setFinalizing(false);
          setMicError("Không thu được âm thanh. Hãy thử ghi âm lại.");
          return;
        }
        const raw = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        void (async () => {
          try {
            await onTranscribeAudio(await blobToWav16k(raw), "recording.wav");
          } catch (error) {
            if (mountedRef.current) {
              setMicError(`Không xử lý được bản ghi: ${error.message}`);
            }
          } finally {
            if (mountedRef.current) setFinalizing(false);
          }
        })();
      };
      mediaRecorderRef.current = recorder;
      recorder.start(1000);
      onStartLive();
      setRecording(true);
      setFinalizing(false);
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
    const recorder = mediaRecorderRef.current;
    if (!recorder || recorder.state === "inactive") return;
    setRecording(false);
    setFinalizing(true);
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    try {
      recorder.stop();
    } catch (error) {
      setFinalizing(false);
      setMicError(`Không thể dừng ghi âm: ${error.message}`);
    } finally {
      stopStream();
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
              disabled={finalizing || transcribing}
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
            disabled={recording || finalizing || transcribing}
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
        </div>

        {recording && (
          <div className="rec-hint" role="status">
            <span className="rec-live-dot" aria-hidden="true" /> Đang ghi âm liên tục.
            <span className="rec-time">{formatTime(elapsedMs / 1000)}</span>
          </div>
        )}
        {finalizing && (
          <div className="inline-status" role="status">
            <span className="spinner spinner-sm" /> Đang hoàn tất và chuẩn bị bản ghi…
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
        {transcribeWarning && (
          <div className="inline-warning" role="status">
            ⚠ {transcribeWarning}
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
            Ghi âm trực tiếp hoặc tải tệp <code>.wav</code>. Toàn bộ
            âm thanh &amp; văn bản được xử lý nội bộ trên máy này.
          </p>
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

          {speakerGroups.length > 0 && (
            <div className="speaker-mapping" aria-label="Xác nhận vai trò theo người nói">
              <div>
                <strong>Nhận diện người nói</strong>
                <p>Xác nhận vai một lần cho mỗi giọng; lựa chọn được áp dụng cho toàn bộ lượt của giọng đó.</p>
              </div>
              <div className="speaker-mapping-list">
                {speakerGroups.map(({ speakerId, utterance }) => (
                  <label className="speaker-mapping-item" key={speakerId}>
                    <span>{speakerId.replace("SPEAKER_", "Speaker ")}</span>
                    <select
                      className="speaker-role-select"
                      aria-label={`Xác nhận vai của ${speakerId.replace("SPEAKER_", "Speaker ")}`}
                      value={utterance.speaker || ""}
                      onChange={(event) => onSpeakerChange?.(
                        utterance.utterance_id,
                        event.target.value || null,
                        speakerId
                      )}
                    >
                      <option value="">Chưa xác định</option>
                      <option value="BS">Bác sĩ</option>
                      <option value="BN">Bệnh nhân</option>
                    </select>
                  </label>
                ))}
              </div>
            </div>
          )}
          {speakerGroups.length === 0 && hasUnassignedSpeaker && (
            <div className="speaker-mapping-note">
              Chưa tách được danh tính giọng nói. Hãy xác nhận vai trò trên các lượt cần thiết.
            </div>
          )}

          <div className="transcript" aria-label="Nội dung hội thoại">
            {utterances.map((utterance) => {
              const quotes = quoteMap.get(utterance.utterance_id) || [];
              const parts = splitHighlight(utterance.text, quotes);
              const isActive = activeUtteranceId === utterance.utterance_id;
              const isPlaying = playingId === utterance.utterance_id;
              const tags = evidence.filter(
                (item) => item.verified && item.utteranceId === utterance.utterance_id
              );
              const speakerClass = utterance.speaker === "BS"
                ? "speaker-bs"
                : utterance.speaker === "BN"
                  ? "speaker-bn"
                  : "speaker-unknown";
              const speakerLabel = utterance.speaker === "BS"
                ? "Bác sĩ"
                : utterance.speaker === "BN"
                  ? "Bệnh nhân"
                  : "Chưa xác định";
              return (
                <div
                  key={utterance.utterance_id}
                  ref={(node) => {
                    if (node) utteranceRefs.current.set(utterance.utterance_id, node);
                    else utteranceRefs.current.delete(utterance.utterance_id);
                  }}
                  className={`utterance ${speakerClass}${
                    isActive ? " is-active" : ""
                  }`}
                  onClick={() => onSelectUtterance(utterance.utterance_id)}
                >
                  <div className="utt-head">
                    <span className={`speaker-badge ${utterance.speaker?.toLowerCase() || "unknown"}`}>
                      {speakerLabel}
                    </span>
                    {utterance.speaker_id ? (
                      <span className="utt-speaker-id">
                        {utterance.speaker_id.replace("SPEAKER_", "Speaker ")}
                      </span>
                    ) : (
                      <select
                        className="speaker-role-select"
                        aria-label={`Xác nhận vai trò ${utterance.utterance_id}`}
                        value={utterance.speaker || ""}
                        onClick={(event) => event.stopPropagation()}
                        onChange={(event) => onSpeakerChange?.(
                          utterance.utterance_id,
                          event.target.value || null
                        )}
                      >
                        <option value="">Chưa xác định</option>
                        <option value="BS">Bác sĩ</option>
                        <option value="BN">Bệnh nhân</option>
                      </select>
                    )}
                    <span className="utt-id">{utterance.utterance_id}</span>
                    <span className="utt-time">
                      {formatTime(utterance.start_time)} – {formatTime(utterance.end_time)}
                    </span>
                    <button
                      type="button"
                      className="utt-delete-btn"
                      title="Xóa khỏi transcript, không xóa âm thanh gốc"
                      aria-label={`Xóa lượt ${utterance.utterance_id} khỏi transcript`}
                      onClick={(event) => {
                        event.stopPropagation();
                        onDeleteUtterance?.(utterance.utterance_id);
                      }}
                    >
                      Xóa lượt
                    </button>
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
