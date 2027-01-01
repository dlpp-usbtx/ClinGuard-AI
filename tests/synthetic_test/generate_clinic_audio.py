import json
import os
import urllib.request
import wave
import numpy as np
from piper.voice import PiperVoice

# ==========================================
# 0. TỰ ĐỘNG TẢI MODEL TỪ HUGGING FACE NẾU CHƯA CÓ
# ==========================================
BASE_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium"
FILES_TO_DOWNLOAD = [
    "vi_VN-vais1000-medium.onnx",
    "vi_VN-vais1000-medium.onnx.json",
]

def ensure_models_downloaded():
    for filename in FILES_TO_DOWNLOAD:
        if not os.path.exists(filename):
            url = f"{BASE_URL}/{filename}"
            print(f"Đang tải {filename} từ Hugging Face...")
            urllib.request.urlretrieve(url, filename)
            print(f"-> Đã tải xong: {filename}")
        else:
            print(f"Đã có sẵn: {filename}")

# Gọi hàm tải ngay trước khi load model (hoặc đặt ở đầu main())
ensure_models_downloaded()

# ==========================================
# 1. CẤU HÌNH ĐƯỜNG DẪN & KỊCH BẢN
# ==========================================
# Tải model từ Hugging Face: rhasspy/piper-voices (thư mục vi/vi_VN/)
# Cần đủ cả cặp file .onnx và .onnx.json nằm cùng thư mục
MODEL_BS_PATH = "vi_VN-vais1000-medium.onnx"
MODEL_BN_PATH = "vi_VN-vais1000-medium.onnx"  # Có thể đổi sang file model thứ 2 nếu bạn có

CLEAN_OUTPUT = "kham_benh_clean.wav"
NOISY_OUTPUT = "kham_benh_noisy.wav"
METADATA_OUTPUT = "kham_benh_transcript.json"

PAUSE_SEC = 0.65       # Khoảng nghỉ giữa các lượt lời (giây)
TARGET_SNR_DB = 18.0   # Độ lớn giọng nói so với nền ồn (15-20 dB là hợp lý cho phòng khám)

# Nếu dùng chung 1 file model .onnx, script sẽ tự chỉnh pitch để tách biệt nam/nữ:
# factor < 1.0 -> trầm hơn (nam), factor > 1.0 -> cao/thanh hơn (nữ)
AUTO_PITCH_SHIFT = (MODEL_BS_PATH == MODEL_BN_PATH)

DIALOGUE = [
    ("BS", "Chào chị, mời chị ngồi. Hôm nay chị thấy trong người không khỏe ở đâu ạ?"),
    ("BN", "Dạ chào bác sĩ. Khoảng hai tuần nay em hay bị đau bụng vùng trên rốn, cứ râm ran nóng rát rất khó chịu ạ."),
    ("BS", "Chị đau âm ỉ liên tục hay đau thành từng cơn? Và cơn đau thường xuất hiện vào lúc nào trong ngày?"),
    ("BN", "Dạ thường là đau âm ỉ, nhưng mấy hôm nay có lúc nó quặn lên. Em để ý hay đau nhất là lúc đói, tầm mười một giờ trưa hoặc gần sáng, ăn nhẹ vào thì đỡ hơn một chút ạ."),
    ("BS", "Đau có lan ra sau lưng hay lên ngực không chị?"),
    ("BN", "Dạ không lan ra sau lưng, nhưng thỉnh thoảng em thấy hơi ợ chua với đầy hơi sau khi ăn tối ạ."),
    ("BS", "Chị có bị buồn nôn, nôn ói, sụt cân hay để ý thấy đi ngoài phân đen không?"),
    ("BN", "Dạ không, em không nôn, không sụt cân. Đi ngoài vẫn bình thường ạ."),
    ("BS", "Dạo này công việc của chị có căng thẳng hay ăn uống thất thường không? Chị có hay dùng thuốc giảm đau hay cà phê, đồ cay nóng không ạ?"),
    ("BN", "Dạ có ạ, tháng này chạy dự án nên em hay thức khuya, bỏ bữa sáng với uống cà phê đen khá nhiều. Hôm kia em có uống thêm một viên giảm đau đầu nữa."),
    ("BS", "À, vậy là các yếu tố nguy cơ khá rõ rồi. Chị có tiền sử dị ứng thuốc gì hay từng bị bệnh dạ dày trước đây chưa?"),
    ("BN", "Dạ em chưa từng dị ứng thuốc gì. Hồi sinh viên có bị đau dạ dày nhẹ một lần nhưng uống thuốc mấy hôm là hết nên không đi khám lại ạ."),
    ("BS", "Rồi, bây giờ tôi sẽ khám vùng bụng cho chị một chút. Chị nằm lên giường khám, gập nhẹ hai đầu gối lại giúp tôi nhé. Chị thấy tức ở đây đúng không?"),
    ("BN", "Dạ đúng rồi bác sĩ, ấn vào vùng đó thấy hơi thốn ạ."),
    ("BS", "Vùng bụng mềm, chỉ ấn đau nhẹ vùng thượng vị, không thấy phản ứng thành bụng. Với các triệu chứng hiện tại, tôi nghĩ nhiều đến khả năng chị bị viêm loét dạ dày tá tràng. Tôi sẽ cho chị làm thêm xét nghiệm kiểm tra vi khuẩn HP và chỉ định nội soi dạ dày nếu cần để đánh giá chính xác mức độ tổn thương, sau đó sẽ kê đơn thuốc phù hợp. Trong lúc chờ kết quả, chị tạm ngưng cà phê, đồ cay nóng, không tự ý uống thuốc giảm đau và cố gắng ăn đúng giờ nhé."),
    ("BN", "Dạ vâng, em cảm ơn bác sĩ ạ."),
]

# ==========================================
# 2. CÁC HÀM XỬ LÝ AUDIO
# ==========================================
def synth_to_pcm(voice: PiperVoice, text: str) -> np.ndarray:
    """Sinh audio thô dạng numpy int16 từ PiperVoice (tương thích cả bản cũ và mới)."""
    chunks = []
    if hasattr(voice, "synthesize_stream_raw"):
        for audio_bytes in voice.synthesize_stream_raw(text):
            chunks.append(np.frombuffer(audio_bytes, dtype=np.int16))
    else:
        for chunk in voice.synthesize(text):
            chunks.append(np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16))
    return np.concatenate(chunks) if chunks else np.array([], dtype=np.int16)

def shift_pitch_simple(pcm: np.ndarray, factor: float) -> np.ndarray:
    """Thay đổi cao độ đơn giản bằng nội suy chỉ số (resampling)."""
    if len(pcm) == 0 or factor == 1.0:
        return pcm
    indices = np.round(np.arange(0, len(pcm), factor)).astype(int)
    indices = indices[indices < len(pcm)]
    return pcm[indices]

def add_ambient_noise(signal: np.ndarray, snr_db: float = TARGET_SNR_DB) -> np.ndarray:
    """Tạo tiếng ồn nền nhẹ (mô phỏng điều hòa/phòng khám) theo mức SNR mục tiêu."""
    sig_float = signal.astype(np.float32) / 32768.0

    rng = np.random.default_rng(42)
    raw_noise = rng.normal(0, 1, len(sig_float)).astype(np.float32)
    # Lọc trung bình trượt (low-pass filter đơn giản) để bỏ tần số cao chói tai
    kernel = np.ones(15, dtype=np.float32) / 15.0
    noise = np.convolve(raw_noise, kernel, mode="same")

    sig_rms = np.sqrt(np.mean(sig_float ** 2) + 1e-12)
    noise_rms = np.sqrt(np.mean(noise ** 2) + 1e-12)
    target_noise_rms = sig_rms / (10.0 ** (snr_db / 20.0))
    scaled_noise = noise * (target_noise_rms / noise_rms)

    mixed = np.clip(sig_float + scaled_noise, -1.0, 1.0)
    return (mixed * 32767.0).astype(np.int16)

def save_wav(filename: str, samples_int16: np.ndarray, sample_rate: int):
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(samples_int16.tobytes())

# ==========================================
# 3. CHƯƠNG TRÌNH CHÍNH
# ==========================================
def main():
    for path in (MODEL_BS_PATH, MODEL_BN_PATH):
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"Không tìm thấy model: {path}\n"
                "Hãy tải cặp file .onnx và .onnx.json từ Hugging Face (rhasspy/piper-voices) đặt cùng thư mục."
            )

    print("Đang nạp mô hình Piper TTS...")
    voice_bs = PiperVoice.load(MODEL_BS_PATH)
    voice_bn = voice_bs if MODEL_BN_PATH == MODEL_BS_PATH else PiperVoice.load(MODEL_BN_PATH)
    sample_rate = voice_bs.config.sample_rate

    pause_samples = np.zeros(int(sample_rate * PAUSE_SEC), dtype=np.int16)
    chunks = []
    metadata = []
    current_sample = 0

    print("Đang sinh audio offline cho từng lượt lời...")
    for idx, (speaker, text) in enumerate(DIALOGUE):
        voice = voice_bs if speaker == "BS" else voice_bn
        pcm = synth_to_pcm(voice, text)

        if AUTO_PITCH_SHIFT:
            factor = 0.90 if speaker == "BS" else 1.08
            pcm = shift_pitch_simple(pcm, factor=factor)

        start_sec = current_sample / sample_rate
        end_sec = (current_sample + len(pcm)) / sample_rate

        metadata.append({
            "id": idx + 1,
            "speaker": speaker,
            "start_sec": round(start_sec, 2),
            "end_sec": round(end_sec, 2),
            "text": text,
        })

        chunks.append(pcm)
        chunks.append(pause_samples)
        current_sample += len(pcm) + len(pause_samples)

    clean_audio = np.concatenate(chunks)
    save_wav(CLEAN_OUTPUT, clean_audio, sample_rate)
    print(f"-> Đã lưu bản sạch: {CLEAN_OUTPUT} ({sample_rate} Hz)")

    noisy_audio = add_ambient_noise(clean_audio, snr_db=TARGET_SNR_DB)
    save_wav(NOISY_OUTPUT, noisy_audio, sample_rate)
    print(f"-> Đã lưu bản có tiếng ồn nền (SNR {TARGET_SNR_DB} dB): {NOISY_OUTPUT}")

    with open(METADATA_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)
    print(f"-> Đã lưu transcript & timestamp: {METADATA_OUTPUT}")

if __name__ == "__main__":
    main()