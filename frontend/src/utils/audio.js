/**
 * Browser-side audio helpers: encode mono 16-bit PCM WAV at 16 kHz so the
 * local faster-whisper backend always receives the format it expects.
 * Everything runs inside the browser — no upload to any external service.
 */

function writeAscii(view, offset, text) {
  for (let i = 0; i < text.length; i += 1) view.setUint8(offset + i, text.charCodeAt(i));
}

/**
 * Encode mono Float32 samples in [-1, 1] as a 16-bit PCM WAV Blob.
 * @param {Float32Array} samples
 * @param {number} sampleRate
 * @returns {Blob}
 */
export function encodeWav(samples, sampleRate) {
  const dataLength = samples.length * 2;
  const buffer = new ArrayBuffer(44 + dataLength);
  const view = new DataView(buffer);

  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + dataLength, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true); // PCM fmt chunk size
  view.setUint16(20, 1, true); // audio format = PCM
  view.setUint16(22, 1, true); // channels = mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeAscii(view, 36, "data");
  view.setUint32(40, dataLength, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }
  return new Blob([view], { type: "audio/wav" });
}

/**
 * Decode any browser-recordable audio Blob (webm/ogg/mp4…) and resample it to
 * mono 16 kHz 16-bit WAV using Web Audio.
 * @param {Blob} blob
 * @returns {Promise<Blob>}
 */
export async function blobToWav16k(blob) {
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  const OfflineCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  if (!AudioCtx || !OfflineCtx) {
    throw new Error("Trình duyệt không hỗ trợ Web Audio API để chuyển đổi sang WAV 16 kHz.");
  }

  const arrayBuffer = await blob.arrayBuffer();
  const audioCtx = new AudioCtx();
  let decoded;
  try {
    decoded = await audioCtx.decodeAudioData(arrayBuffer.slice(0));
  } finally {
    if (typeof audioCtx.close === "function") {
      try {
        await audioCtx.close();
      } catch {
        /* ignore */
      }
    }
  }

  const targetRate = 16000;
  const frames = Math.max(1, Math.ceil((decoded.duration || 0) * targetRate));
  const offline = new OfflineCtx(1, frames, targetRate);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start(0);
  const rendered = await offline.startRendering();
  return encodeWav(rendered.getChannelData(0), targetRate);
}
