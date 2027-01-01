"""Small offline multinomial text classifier for provisional clinical speaker roles.

The examples are illustrative training data, not a validated clinical model.
Voice identity and conversational role are separate. Predictions may abstain.
"""
from collections import Counter
from functools import lru_cache
import math
import re
import unicodedata

from clinguard.core.schemas import Utterance

_EXAMPLES = {
    "BS": (
        "Hôm nay bác đến khám vì lý do gì?",
        "Anh bị đau từ khi nào?",
        "Bác có sốt hay khó thở không?",
        "Mức độ đau từ một đến mười là bao nhiêu?",
        "Anh có đang uống thuốc gì không?",
        "Trước đây chị có bệnh nền nào không?",
        "Gia đình có ai mắc bệnh này không?",
        "Chị có tiền sử dị ứng thuốc không?",
        "Tôi sẽ đo huyết áp cho anh nhé.",
        "Để tôi nghe tim phổi một chút.",
        "Bây giờ tôi sẽ khám bụng cho bác.",
        "Anh nằm ngửa giúp tôi nhé.",
        "Chị hít sâu rồi thở ra từ từ.",
        "Tôi đề nghị làm thêm xét nghiệm.",
        "Tôi kê đơn thuốc và hẹn tái khám.",
        "Nếu triệu chứng tăng thì quay lại khám.",
        "Anh có thấy đau ở vị trí này không?",
        "Bác đã dùng thuốc gì để điều trị chưa?",
        "Chị mô tả rõ cơn đau giúp tôi.",
        "Tôi kiểm tra lại kết quả xét nghiệm nhé.",
        "Kết quả khám hôm nay tôi sẽ giải thích cho anh.",
        "Mời bệnh nhân ngồi xuống đây.",
        "Anh vui lòng cho tôi biết cân nặng.",
        "Chị uống thuốc theo hướng dẫn trên đơn nhé.",
    ),
    "BN": (
        "Tôi bị đau đầu từ hôm qua.",
        "Em bị ho mấy ngày nay rồi ạ.",
        "Tôi thấy chóng mặt khi đứng dậy.",
        "Cháu bị sốt từ tối hôm qua.",
        "Tôi đau bụng khoảng ba ngày rồi.",
        "Mỗi lần ăn xong tôi thấy buồn nôn.",
        "Tôi có tiền sử tăng huyết áp.",
        "Tôi đang uống thuốc đều mỗi ngày.",
        "Tôi đang dùng thuốc theo đơn cũ.",
        "Tôi từng bị dị ứng với penicillin.",
        "Tôi chưa từng bị dị ứng thuốc.",
        "Tôi đã điều trị ở bệnh viện tuần trước.",
        "Dạ không có khó thở ạ.",
        "Dạ có, tôi bị đau nhiều vào ban đêm.",
        "Tôi nặng khoảng sáu mươi cân.",
        "Tôi uống thuốc sáng và tối.",
        "Bé nhà tôi ho từ hôm thứ hai.",
        "Thưa bác sĩ tôi thấy mệt lắm.",
        "Bác sĩ cho tôi hỏi khi nào tái khám ạ?",
        "Tôi có cần xét nghiệm không bác sĩ?",
        "Dạ vâng tôi hiểu rồi ạ.",
        "Tôi bị bệnh tim từ nhiều năm trước.",
        "Tôi không uống thuốc nào khác.",
        "Tôi thấy đỡ hơn sau khi nghỉ ngơi.",
    ),
}


def _features(text: str) -> Counter:
    text = unicodedata.normalize("NFC", text).lower()
    words = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
    features = Counter("w:" + word for word in words)
    features.update("b:" + a + " " + b for a, b in zip(words, words[1:]))
    if "?" in text:
        features["punct:question"] += 1
    # Learn the importance of common conversational constructions alongside
    # word n-grams. These features alone never determine a role.
    patterns = {
        "address_question": r"\b(?:anh|chị|bác|cô|chú)\s+(?:có|đã|bị|thấy|đang)\b",
        "self_report": r"\b(?:tôi|em|cháu)\s+(?:bị|đau|thấy|đang|nặng|từng|chưa)\b",
        "clinician_plan": r"\b(?:tôi sẽ|để tôi|tôi kê|tôi kiểm tra)\b",
        "address_doctor": r"\b(?:thưa bác sĩ|bác sĩ cho|không bác sĩ)\b",
        "patient_reply": r"\b(?:dạ|thưa bác sĩ)\b",
    }
    for name, pattern in patterns.items():
        if re.search(pattern, text):
            features["pattern:" + name] += 3
    return features


@lru_cache(maxsize=1)
def _model():
    counts = {role: sum((_features(s) for s in examples), Counter())
              for role, examples in _EXAMPLES.items()}
    vocab = set().union(*(counter.keys() for counter in counts.values()))
    totals = {role: sum(counter.values()) for role, counter in counts.items()}
    return counts, vocab, totals


def _evidence(text: str) -> tuple[float, int]:
    counts, vocab, totals = _model()
    features = _features(text)
    known = {key: value for key, value in features.items() if key in vocab}
    if len(known) < 3:
        return 0.0, 0
    scores = {}
    for role in ("BS", "BN"):
        denominator = totals[role] + len(vocab)
        scores[role] = sum(min(n, 2) * math.log((counts[role][key] + 1) / denominator)
                           for key, n in known.items())
    size = sum(known.values())
    return (scores["BS"] - scores["BN"]) / size, size


def suggest_roles(utterances: list[Utterance]) -> dict[str, str]:
    """Suggest per voice when available, otherwise per utterance. Never confirm."""
    groups: dict[str, list[Utterance]] = {}
    for u in utterances:
        groups.setdefault(u.speaker_id or u.utterance_id, []).append(u)
    result = {}
    for group in groups.values():
        evidence = [_evidence(u.text) for u in group]
        usable = [(score, min(size, 12)) for score, size in evidence if size]
        if not usable:
            continue
        score = sum(s * weight for s, weight in usable) / sum(w for _, w in usable)
        # A small margin or conflicting evidence should remain unlabelled.
        if abs(score) < 0.20:
            continue
        role = "BS" if score > 0 else "BN"
        for u in group:
            result[u.utterance_id] = role
    return result


def attach_role_suggestions(utterances: list[Utterance]) -> None:
    suggestions = suggest_roles(utterances)
    for u in utterances:
        if not u.speaker:
            u.speaker_suggestion = suggestions.get(u.utterance_id)
