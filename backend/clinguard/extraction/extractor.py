"""Medical record extraction: local LLM + strict verbatim quote verification.

* ``verify_quotes``            — deterministic substring verification (pure Python)
* ``build_system_prompt``      — injects the selected MoH template (29 templates)
* ``extract_medical_record``   — calls the local llama.cpp LLM or the
                                  deterministic mock extractor, validates the JSON
                                  against the Pydantic contract and verifies quotes.

Zero-Data-Egress: the LLM endpoint must be a loopback/private on-premise host.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import unicodedata
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

import httpx

from clinguard.core.config import settings
from clinguard.core.schemas import (
    ExtractRequest,
    ExtractedMedicalRecord,
    ExtractedSectionRecord,
    FormFieldDef,
    GroundedEntity,
    PatientDemographics,
    TemplateSummary,
    Utterance,
)


class ExtractorError(RuntimeError):
    """Raised when the local LLM is unreachable or returns unusable output."""


# ---------------------------------------------------------------------------
# 1. Verbatim quote verification
# ---------------------------------------------------------------------------
_WS_RE = re.compile(r"\s+")


def normalize_quote_text(text: str) -> str:
    """Lower-case, Unicode NFC, collapse all whitespace runs to one space."""
    if text is None:
        return ""
    normalized = unicodedata.normalize("NFC", str(text))
    return _WS_RE.sub(" ", normalized).strip().lower()


def verify_grounded_entity(
    entity: Optional[GroundedEntity],
    utterance_map: Dict[str, Utterance],
) -> Optional[GroundedEntity]:
    """Return a copy of ``entity`` whose ``verified`` flag is computed here.

    An entity is verified iff its normalized ``quote`` is a non-empty substring
    of the normalized text of the utterance referenced by ``utterance_id``.
    Any ``verified`` value previously set (e.g. by the LLM) is ignored.
    """
    if entity is None:
        return None
    quote_norm = normalize_quote_text(entity.quote)
    utterance = utterance_map.get(entity.utterance_id)
    verified = False
    if quote_norm and utterance is not None:
        verified = quote_norm in normalize_quote_text(utterance.text)
    return entity.model_copy(update={"verified": verified})


def verify_quotes(
    record: ExtractedMedicalRecord,
    utterances: Sequence[Utterance],
) -> ExtractedMedicalRecord:
    """Verify every grounded entity of ``record`` (core fields + specialty fields).

    Returns a new record; the input is not mutated. Entities that fail the
    substring check keep ``verified=False`` so the UI can flag them clearly and
    clinicians never mistake them for evidence.
    """
    utterance_map = {u.utterance_id: u for u in utterances}
    updated = record.model_copy(deep=True)

    updated.chief_complaint = verify_grounded_entity(updated.chief_complaint, utterance_map)
    updated.history_of_present_illness = verify_grounded_entity(
        updated.history_of_present_illness, utterance_map
    )
    updated.past_medical_history = [
        e for e in (verify_grounded_entity(item, utterance_map) for item in updated.past_medical_history) if e
    ]
    updated.allergies = [
        e for e in (verify_grounded_entity(item, utterance_map) for item in updated.allergies) if e
    ]
    updated.current_meds = [
        e for e in (verify_grounded_entity(item, utterance_map) for item in updated.current_meds) if e
    ]
    updated.clinical_examination = [
        e for e in (verify_grounded_entity(item, utterance_map) for item in updated.clinical_examination) if e
    ]
    updated.specialty_fields = {
        key: verify_grounded_entity(value, utterance_map)
        for key, value in updated.specialty_fields.items()
    }
    return updated


# ---------------------------------------------------------------------------
# 2. Prompt construction (template injection)
# ---------------------------------------------------------------------------
def _template_fields_block(template: TemplateSummary) -> str:
    if not template.add_on_fields:
        return "(không có mục đặc thù)"
    lines = []
    for field in template.add_on_fields:
        hint = f" — {field.hint}" if field.hint else ""
        lines.append(f'- "{field.key}": {field.label}{hint}')
    return "\n".join(lines)


def _extractable_form_fields(template: TemplateSummary) -> List[FormFieldDef]:
    return [field for section in template.form_sections for field in section.fields if field.extract]


def _section_response_schema(template: TemplateSummary, utterances: Sequence[Utterance]) -> Dict[str, Any]:
    """Constrain sparse citations to eligible field keys and existing utterance IDs."""
    longest_utterance = max((len(u.text) for u in utterances), default=0)
    citation = {
        "type": "object",
        "properties": {
            "field": {"type": "string", "enum": [field.key for field in _extractable_form_fields(template)]},
            "utterance_id": {"type": "string", "enum": list(dict.fromkeys(u.utterance_id for u in utterances))},
            "quote": {"type": "string", "maxLength": max(longest_utterance, 1)},
        },
        "required": ["field", "utterance_id", "quote"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"fields": {"type": "array", "items": citation}},
        "required": ["fields"],
        "additionalProperties": False,
    }


def build_system_prompt(template: TemplateSummary) -> str:
    """System prompt for the local LLM with the chosen MoH template injected."""
    if template.form_sections:
        fields = [
            f"- {field.key}: {field.label}" + (" (có thể lặp mã nếu có nhiều mục)" if field.kind == "list" else "")
            for field in _extractable_form_fields(template)
        ]
        field_list = "\n".join(fields)
        return f"""Trích nguyên văn dữ kiện bệnh án {template.name} ({template.source_code or template.official_code}) từ hội thoại.
Dùng các mã trường sau cho thông tin về người bệnh hoặc kết quả bác sĩ ghi nhận trong phiên này:
{field_list}

Trả JSON dạng {{"fields":[{{"field":"chief_complaint","utterance_id":"utt_02","quote":"Tôi ho hai ngày rồi"}}]}}.
Mỗi phần tử có mã "field" ở trên, mã "utterance_id" đúng lượt lời và "quote" là đoạn nguyên văn
ngắn nhất đủ để chứng minh giá trị của chính trường đó. Có thể lặp mã allergies hoặc current_meds
khi có thêm dị nguyên hoặc thuốc khác. Bỏ qua trường thiếu dữ kiện, không dùng đại từ hoặc
câu không liên quan để điền ô. Nếu không có dữ kiện thì trả {{"fields":[]}}.

Giữ ngữ cảnh và đơn vị trong trích dẫn, ví dụ "cân nặng 63 kg", "huyết áp 120/80".
Không dùng câu hỏi làm kết quả, không điền số đo, chẩn đoán, tiên lượng hay điều trị suy đoán.
Với khám theo cơ quan, phân biệt triệu chứng bệnh nhân kể với kết quả bác sĩ khám.
Chỉ ghi chẩn đoán, tóm tắt hoặc hướng điều trị thực sự được bác sĩ phát biểu.
Chỉ ghi dị ứng đã được khẳng định vào allergies. Nếu bệnh nhân nói rõ không có dị ứng,
ghi nguyên câu vào allergy_denial. Không suy ra không dị ứng khi chưa có thông tin.
Chỉ ghi thuốc hiện đang dùng vào current_meds, loại thuốc dự kiến kê, đã ngừng và thuốc của người khác.
Không tự thêm mã ICD, thông tin hành chính hay tổng kết. Chỉ trả JSON."""

    sections = "\n".join(f"- {section}" for section in template.sections)
    specialty_keys = ", ".join(f'"{f.key}"' for f in template.add_on_fields) or "(trống)"
    return f"""Bạn là trợ lý ghi chép bệnh án lâm sàng cho bác sĩ Việt Nam. Bạn CHỈ trích xuất thông tin có thật trong hội thoại vào đúng mẫu bệnh án chuẩn của Bộ Y tế.

MẪU BỆNH ÁN BẮT BUỘC: {template.name} (template_id = "{template.template_id}", chuyên khoa: {template.specialty})
Các phần của mẫu:
{sections or '(không có)'}

Các mục đặc thù chuyên khoa (specialty_fields) của mẫu này:
{_template_fields_block(template)}

QUY TẮC BẮT BUỘC:
1. Chỉ trích xuất thông tin được nói rõ trong hội thoại. Mục nào KHÔNG xuất hiện trong hội thoại thì trả về null (với trường đơn) hoặc [] (với danh sách). Tuyệt đối không suy diễn, không bịa, không tự điền giá trị mặc định.
2. Mỗi thực thể phải là một đối tượng {{"value": "...", "quote": "...", "utterance_id": "utt_XX"}}. "quote" phải là chuỗi con NGUYÊN VĂN từng ký tự của đúng utterance_id; "value" là tóm tắt chuẩn hóa ngắn gọn.
3. suggested_icd10: chỉ gồm mã ICD-10 phù hợp với chẩn đoán được nêu trong hội thoại; nếu không có chẩn đoán thì trả về [].
4. demographics: age (số nguyên tuổi), sex ("M" hoặc "F"), weight_kg (kg), serum_creatinine_mg_dl (mg/dL). Thiếu thông tin nào thì để null cho thông tin đó.
5. specialty_fields phải có ĐỦ các khóa sau, mỗi khóa là một thực thể hoặc null: {specialty_keys}.
6. Không thêm khóa ngoài danh sách trên. Chỉ trả về DUY NHẤT một đối tượng JSON hợp lệ, không giải thích, không đánh dấu code fence.
7. Đọc cả câu hỏi và câu trả lời kế tiếp. Tiền sử bệnh và thuốc đang dùng có thể được nêu trong cùng một lượt lời. Ghi riêng từng bệnh hoặc thuốc vào danh sách tương ứng, giữ liều và tần suất nếu được nói rõ. Phân biệt thuốc đang dùng với thuốc đã ngừng, thuốc dự kiến kê và thuốc của người nhà. Không biến câu hỏi hoặc phủ định thành thông tin dương tính. Nếu vai trò người nói chưa xác định, không suy đoán vai trò chỉ từ nhãn; chỉ ghi nhận dữ kiện khi nội dung lời nói tự nó đủ rõ.
8. Ví dụ, câu "Tôi có tăng huyết áp 5 năm, đang uống Amlodipine 5mg mỗi sáng" có một phần tử trong past_medical_history và một phần tử trong current_meds. Mỗi phần tử có value, quote nguyên văn và utterance_id của chính câu đó.
9. Đặc biệt, chief_complaint và history_of_present_illness KHÔNG ĐƯỢC là chuỗi đơn mà PHẢI là đối tượng {{"value": "...", "quote": "...", "utterance_id": "utt_XX"}} (hoặc null nếu không có). Ví dụ: với [utt_02] "Tôi bị đau bụng âm ỉ hai ngày nay", ghi "chief_complaint": {{"value": "Đau bụng âm ỉ", "quote": "đau bụng âm ỉ", "utterance_id": "utt_02"}} và "history_of_present_illness": {{"value": "Đau bụng âm ỉ 2 ngày", "quote": "Tôi bị đau bụng âm ỉ hai ngày nay", "utterance_id": "utt_02"}}.

Cấu trúc JSON bắt buộc:
{{
  "template_id": "{template.template_id}",
  "template_name": "{template.name}",
  "demographics": {{"age": null, "sex": null, "weight_kg": null, "serum_creatinine_mg_dl": null}},
  "chief_complaint": null,
  "history_of_present_illness": null,
  "past_medical_history": [],
  "allergies": [],
  "current_meds": [],
  "clinical_examination": [],
  "suggested_icd10": [],
  "specialty_fields": {{ {", ".join(f'"{f.key}": null' for f in template.add_on_fields)} }}
}}"""


def build_user_prompt(template: TemplateSummary, utterances: Sequence[Utterance]) -> str:
    lines = [
        f"Hội thoại khám bệnh (mẫu bệnh án: {template.name} — {template.template_id}):",
        "",
    ]
    for u in utterances:
        speaker = {
            "BS": "BS (Bác sĩ)",
            "BN": "BN (Bệnh nhân)",
            None: "Người nói chưa xác định",
        }[u.speaker]
        lines.append(f'[{u.utterance_id}] {speaker} ({u.start_time:.1f}s–{u.end_time:.1f}s): "{u.text}"')
    lines.append("")
    lines.append(
        "Hãy trích xuất bệnh án theo đúng mẫu Bộ Y tế đã chỉ định và trả về JSON duy nhất."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Zero-Data-Egress guard for the LLM endpoint
# ---------------------------------------------------------------------------
def is_local_endpoint(url: str) -> bool:
    """True iff host is loopback, a private/link-local IP or an on-prem name."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.strip().lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        pass
    # On-premise hostname (single label, or explicit internal suffix). If it
    # resolves, every address must be private; an unresolvable LAN name cannot
    # receive data, so it is allowed (the request itself will fail cleanly).
    if "." not in host or host.endswith((".local", ".lan", ".internal", ".home", ".on-prem")):
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            return True
        addresses = {info[4][0] for info in infos}
        return bool(addresses) and all(_is_private_ip(addr) for addr in addresses)
    # Any other public-looking domain: resolve and require every address private.
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    addresses = {info[4][0] for info in infos}
    return bool(addresses) and all(_is_private_ip(addr) for addr in addresses)


def _is_private_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local


def call_local_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    base_url: Optional[str] = None,
    response_schema: Optional[Dict[str, Any]] = None,
) -> str:
    """POST to the self-hosted llama.cpp OpenAI-compatible endpoint."""
    url = (base_url or settings.llm_base_url).rstrip("/") + "/chat/completions"
    if not settings.allow_remote_llm and not is_local_endpoint(url):
        raise ExtractorError(
            "LLM endpoint phải là địa chỉ nội bộ (localhost/LAN on-premise); "
            "từ chối gọi dịch vụ bên ngoài để bảo đảm Zero-Data-Egress."
        )
    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": settings.llm_temperature,
        "max_tokens": settings.llm_max_tokens,
        "response_format": {"type": "json_object"},
    }
    if response_schema is not None:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "medical_record_fields", "schema": response_schema},
        }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
            response = client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise ExtractorError("Local LLM quá thời gian chờ. Kiểm tra lại llama.cpp nội bộ.") from exc
    except httpx.HTTPError as exc:
        raise ExtractorError(f"Không gọi được Local LLM tại {settings.llm_base_url}: {exc}") from exc
    except ValueError as exc:
        raise ExtractorError("Local LLM trả về dữ liệu không phải JSON.") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ExtractorError("Phản hồi của Local LLM sai cấu trúc OpenAI-compatible.") from exc
    if not isinstance(content, str) or not content.strip():
        raise ExtractorError("Local LLM trả về nội dung rỗng.")
    return content


# ---------------------------------------------------------------------------
# 4. Parsing and schema enforcement
# ---------------------------------------------------------------------------
def parse_llm_json(content: str) -> Dict[str, Any]:
    """Extract the JSON object from an LLM answer (tolerates ``` fences)."""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ExtractorError("Local LLM không trả về đối tượng JSON hợp lệ.")
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ExtractorError(f"JSON từ Local LLM không hợp lệ: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise ExtractorError("JSON từ Local LLM phải là một đối tượng.")
    return parsed


def _clean_entity(raw: Any) -> Optional[Dict[str, Any]]:
    if raw is None:
        return None
    if isinstance(raw, GroundedEntity):
        return raw.model_dump()
    # Some local models return a bare string for an absent or populated field.
    # It has no cited utterance, so it cannot be accepted as grounded evidence.
    if not isinstance(raw, dict):
        return None
    value = raw.get("value")
    quote = raw.get("quote")
    utterance_id = raw.get("utterance_id")
    if value is None or quote is None or utterance_id is None:
        return None
    return {
        "value": str(value).strip(),
        "quote": str(quote),
        "utterance_id": str(utterance_id),
        "verified": False,  # never trust the LLM here; verify_quotes decides
    }


def _clean_entity_list(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw:
        entity = _clean_entity(item)
        if entity is not None:
            cleaned.append(entity)
    return cleaned


def _clean_icd10(raw: Any) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    codes: List[str] = []
    for item in raw:
        code = str(item).strip().upper()
        if code and re.fullmatch(r"[A-Z][0-9]{2}(?:\.[0-9A-Z]{1,4})?", code) and code not in codes:
            codes.append(code)
    return codes[:10]


def _clean_demographics(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}

    age = raw.get("age")
    if isinstance(age, (int, float)) and not isinstance(age, bool):
        age_int = int(age)
        if 0 <= age_int <= 120:
            out["age"] = age_int

    sex = raw.get("sex")
    if isinstance(sex, str) and sex.strip().upper() in ("M", "F"):
        out["sex"] = sex.strip().upper()

    for key in ("weight_kg", "serum_creatinine_mg_dl"):
        value = raw.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            out[key] = float(value)
    return out


def normalize_extracted_record(
    raw: Dict[str, Any],
    template: TemplateSummary,
) -> ExtractedMedicalRecord:
    """Force template identity, keep only template add-on keys, validate."""
    allowed_keys = [field.key for field in template.add_on_fields]
    raw_specialty = raw.get("specialty_fields") if isinstance(raw.get("specialty_fields"), dict) else {}

    specialty_fields: Dict[str, Optional[Dict[str, Any]]] = {}
    for key in allowed_keys:
        specialty_fields[key] = _clean_entity(raw_specialty.get(key))

    normalized: Dict[str, Any] = {
        # Identity always comes from the database template, never from the LLM.
        "template_id": template.template_id,
        "template_name": template.name,
        "demographics": _clean_demographics(raw.get("demographics")),
        "chief_complaint": _clean_entity(raw.get("chief_complaint")),
        "history_of_present_illness": _clean_entity(raw.get("history_of_present_illness")),
        "past_medical_history": _clean_entity_list(raw.get("past_medical_history")),
        "allergies": _clean_entity_list(raw.get("allergies")),
        "current_meds": _clean_entity_list(raw.get("current_meds")),
        "clinical_examination": _clean_entity_list(raw.get("clinical_examination")),
        "suggested_icd10": _clean_icd10(raw.get("suggested_icd10")),
        "specialty_fields": specialty_fields,
    }
    try:
        return ExtractedMedicalRecord.model_validate(normalized)
    except Exception as exc:  # pydantic ValidationError
        raise ExtractorError(f"Dữ liệu trích xuất không khớp schema bệnh án: {exc}") from exc


# ---------------------------------------------------------------------------
# 5. Deterministic mock extractor (demo / tests — no LLM weights required)
# ---------------------------------------------------------------------------
_VIET_ALPHA = "A-Za-zÀ-ỹĂăÂâĐđÊêÔôƠơƯư"


def _short_value(text: str, max_len: int = 110) -> str:
    value = re.sub(r"\s+", " ", text).strip()
    if len(value) > max_len:
        value = value[: max_len - 1].rstrip() + "…"
    return value


def _entity(u: Utterance, value: Optional[str] = None) -> GroundedEntity:
    return GroundedEntity(
        value=(value or _short_value(u.text)),
        quote=u.text,
        utterance_id=u.utterance_id,
        verified=False,
    )


def _is_question_like(text: str) -> bool:
    stripped = text.strip().lower()
    if stripped.endswith("?"):
        return True
    if stripped.endswith("không") or stripped.endswith("không.") or "gì không" in stripped:
        return True
    if re.search(r"^(?:cô|anh|chị|bác|ông|bà|cháu|em)\b.*\b(?:gì|nào)\b", stripped):
        return True
    # ASR commonly emits a period for clinical questions. Interrogative content
    # must not become a medication/history statement just because '?' is absent.
    if re.search(r"\b(?:thuốc|bệnh|triệu chứng)\s+(?:gì|nào)\b|\b(?:bao lâu|bao nhiêu|từ khi nào)\b", stripped):
        return True
    return False


def _parse_demographics(utterances: Sequence[Utterance]) -> PatientDemographics:
    age: Optional[int] = None
    sex: Optional[str] = None
    weight: Optional[float] = None
    scr: Optional[float] = None

    for u in utterances:
        text = u.text
        lower = text.lower()

        if age is None:
            m = re.search(r"(\d{1,3})\s*tuổi", lower)
            if m:
                candidate = int(m.group(1))
                if 0 <= candidate <= 120:
                    age = candidate

        if sex is None:
            if re.search(r"\bnữ\b|\bbé gái\b", lower):
                sex = "F"
            elif re.search(r"\bnam\b|\bbé trai\b", lower):
                sex = "M"

        if weight is None:
            for m in re.finditer(r"(\d{1,3}(?:[.,]\d+)?)\s*kg\b", lower):
                prefix = lower[max(0, m.start() - 35) : m.start()]
                if any(token in prefix for token in ("lúc sinh", "khi sinh", "sinh nặng", "cân nặng lúc sinh")):
                    continue
                candidate = float(m.group(1).replace(",", "."))
                if 0 < candidate < 500:
                    weight = candidate
                break

        if scr is None:
            m = re.search(r"creatinin\w*[^0-9]{0,30}(\d+(?:[.,]\d+)?)\s*mg\s*/\s*d?l", lower)
            if m:
                candidate = float(m.group(1).replace(",", "."))
                if 0 < candidate < 50:
                    scr = candidate

    return PatientDemographics(age=age, sex=sex, weight_kg=weight, serum_creatinine_mg_dl=scr)  # type: ignore[arg-type]


def _extract_chief_complaint(utterances: Sequence[Utterance]) -> Optional[GroundedEntity]:
    for index, u in enumerate(utterances):
        lower = u.text.lower()
        if "lý do" in lower and ("?" in u.text or "gì" in lower):
            if index + 1 < len(utterances):
                answer = utterances[index + 1]
                value = re.sub(r"^(Tôi|Cháu|Bé|Bác)\s+(bị|có|thấy)\s+", "", _short_value(answer.text))
                value = value.rstrip(". ").strip() or _short_value(answer.text)
                return _entity(answer, value)
    return None


_HPI_KEYWORDS = ("bắt đầu", "âm ỉ", "tăng dần", "diễn biến", "sốt cao", "ho có đờm", "ho đờm", "kể từ", "đột ngột")


def _extract_hpi(utterances: Sequence[Utterance]) -> Optional[GroundedEntity]:
    for u in utterances:
        if _is_question_like(u.text):
            continue
        lower = u.text.lower()
        if any(keyword in lower for keyword in _HPI_KEYWORDS):
            return _entity(u)
    return None


def _extract_past_history(utterances: Sequence[Utterance]) -> List[GroundedEntity]:
    out: List[GroundedEntity] = []
    for index, u in enumerate(utterances):
        if _is_question_like(u.text):
            continue
        lower = u.text.lower()
        match = re.search(r"(?:tiền sử(?: bệnh| bản thân)?|bệnh nền)\s*(?:là|gồm|:)?\s+(.+)", u.text, re.IGNORECASE)
        if match and re.search(r"(?:gia đình|bố|mẹ|anh trai|chị gái)\s+(?:có|mắc|bị|tiền sử)", lower[:match.end()]):
            continue
        value = match.group(1) if match else None
        if value and re.match(r"(?:dị ứng|gia đình|không|chưa|gì|nào)", value, re.IGNORECASE):
            value = None
        if value is None and index and utterances[index - 1].text.rstrip().endswith("?"):
            question = utterances[index - 1].text.lower()
            if u.speaker == "BN" and ("bệnh nền" in question or "tiền sử bệnh" in question) and "dị ứng" not in question:
                value = u.text
        if value:
            value = re.split(r"[,;.!?]|\b(?:đang (?:uống|dùng)|hiện (?:uống|dùng)|dị ứng)\b", value, maxsplit=1, flags=re.IGNORECASE)[0].strip()
            if value and not re.search(r"\b(?:không|chưa|chưa rõ)\b", value, re.IGNORECASE):
                for part in re.split(r"\s+và\s+", value, flags=re.IGNORECASE):
                    if part.strip():
                        out.append(_entity(u, _short_value(part.strip())))
    return out


def _extract_allergies(utterances: Sequence[Utterance]) -> List[GroundedEntity]:
    out: List[GroundedEntity] = []
    for u in utterances:
        if _is_question_like(u.text):
            continue
        lower = u.text.lower()
        if "dị ứng" not in lower:
            continue
        # Negative statements ("không dị ứng thuốc gì") are not allergies.
        if re.search(r"không\s+(?:bị\s+|có\s+)?dị ứng", lower):
            continue
        match = re.search(
            rf"dị ứng\s+(?:thuốc\s+|với\s+)?([{_VIET_ALPHA}][{_VIET_ALPHA}0-9\-/]*)",
            u.text,
            re.IGNORECASE,
        )
        value = match.group(1) if match else _short_value(u.text)
        out.append(_entity(u, value))
    return out


def _extract_current_meds(utterances: Sequence[Utterance]) -> List[GroundedEntity]:
    out: List[GroundedEntity] = []
    for index, u in enumerate(utterances):
        if _is_question_like(u.text):
            continue
        lower = u.text.lower()
        if re.search(r"(?:không|chưa|ngừng|dừng|từng|trước đây)\s+(?:còn\s+)?(?:đang\s+)?(?:uống|dùng)", lower):
            continue
        match = re.search(r"(?:đang (?:uống|dùng)|hiện (?:uống|dùng)|dùng thường xuyên)\s+(?:thuốc\s+)?(.+)", u.text, re.IGNORECASE)
        if not match and index and u.speaker == "BN" and utterances[index - 1].text.rstrip().endswith("?"):
            if "thuốc" in utterances[index - 1].text.lower() and "dị ứng" not in utterances[index - 1].text.lower():
                match = re.search(r"(?:tôi|cháu|em)\s+(?:uống|dùng)\s+(?:thuốc\s+)?(.+)", u.text, re.IGNORECASE)
        if not match:
            continue
        tail = re.split(r"[;!?]|(?<!\d)\.(?!\d)|\b(?:trước đây|nhưng|đã ngừng|đã dừng)\b", match.group(1), maxsplit=1, flags=re.IGNORECASE)[0]
        for part in re.split(r",(?!\d)|\s+và\s+|\s+với\s+", tail, flags=re.IGNORECASE):
            name = re.split(r"\s+(?:mỗi|hằng|hàng|ngày|sáng|tối|đều|để|theo)\b", part, maxsplit=1, flags=re.IGNORECASE)[0].strip(" :")
            if name and not re.search(r"\b(?:không|chưa|dị ứng)\b", name, re.IGNORECASE):
                out.append(_entity(u, _short_value(name)))
    return out


def _recover_list_fields(raw: Dict[str, Any], utterances: Sequence[Utterance]) -> Dict[str, Any]:
    """Recover verbatim list values and explicit statements omitted by the local model."""
    result = dict(raw)
    for field, fallback in (
        ("past_medical_history", _extract_past_history),
        ("current_meds", _extract_current_meds),
        ("allergies", _extract_allergies),
    ):
        items = result.get(field)
        if not isinstance(items, list):
            items = [items] if items else []
        recovered = []
        for item in items:
            if not isinstance(item, str):
                source = next((u for u in utterances if isinstance(item, dict)
                               and u.utterance_id == item.get("utterance_id")), None)
                if source is None or not _is_question_like(source.text):
                    recovered.append(item)
                continue
            value = item.strip()
            if not value:
                continue
            for utterance in utterances:
                text = normalize_quote_text(utterance.text)
                if (normalize_quote_text(value) in text and not _is_question_like(utterance.text)
                        and not re.search(r"\b(?:không|chưa|ngừng|dừng|từng)\b", text)):
                    recovered.append(_entity(utterance, value).model_dump())
                    break
        for entity in fallback(utterances):
            candidate = normalize_quote_text(entity.value)
            if field == "allergies":
                # Repair an LLM-edited quotation only from an explicit positive
                # allergy statement whose term matches exactly. No fuzzy drug
                # match, invented quote, or weakening of verify_quotes.
                for item in recovered:
                    if not isinstance(item, dict) or normalize_quote_text(item.get("value", "")) != candidate:
                        continue
                    source = next((u for u in utterances if u.utterance_id == item.get("utterance_id")), None)
                    quote = normalize_quote_text(item.get("quote", ""))
                    if source is None or not quote or quote not in normalize_quote_text(source.text):
                        item["quote"] = entity.quote
                        item["utterance_id"] = entity.utterance_id
                        item["verified"] = False
            values = [
                normalize_quote_text(item.get("value", "")) for item in recovered if isinstance(item, dict)
            ]
            if candidate and not any(candidate in value or value in candidate for value in values if value):
                recovered.append(entity.model_dump())
        result[field] = recovered
    return result


_EXAM_KEYWORDS = (
    "khám ", "nghe ", "ran ẩm", "ran nổ", "ran ngáy", "đo huyết áp", "huyết áp", "tiếng tim",
    "tiếng thổi", "mạch ", "spO2", "nhịp thở", "phản xạ",
)


def _extract_clinical_exam(utterances: Sequence[Utterance]) -> List[GroundedEntity]:
    out: List[GroundedEntity] = []
    for u in utterances:
        if _is_question_like(u.text):
            continue
        lower = u.text.lower()
        if any(keyword in lower for keyword in _EXAM_KEYWORDS):
            out.append(_entity(u))
    return out


_ICD10_RULES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("viêm phổi",), "J18.9"),
    (("tăng huyết áp",), "I10"),
    (("đái tháo đường", "tiểu đường"), "E11.9"),
    (("đau đầu",), "R51"),
    (("sốt",), "R50.9"),
)


def _extract_icd10(utterances: Sequence[Utterance]) -> List[str]:
    full_text = " ".join(u.text.lower() for u in utterances)
    codes: List[str] = []
    for keywords, code in _ICD10_RULES:
        if any(keyword in full_text for keyword in keywords) and code not in codes:
            codes.append(code)
    if re.search(r"\bho\b", full_text) and "R05" not in codes:
        codes.append("R05")
    return codes


_SPECIALTY_RULES: Dict[str, Tuple[str, ...]] = {
    "diet_sleep": ("ăn ngủ", "ăn uống", "giấc ngủ", "đại tiểu tiện", "ngủ nghỉ"),
    "chronic_disease_management": ("theo dõi bệnh", "tái khám", "bệnh mạn tính", "quản lý bệnh"),
    "birth_history": ("sinh đủ tháng", "sinh thiếu tháng", "lúc sinh", "sinh thường", "sinh mổ"),
    "feeding_history": ("bú mẹ", "sữa công thức", "ăn dặm", "bú sữa"),
    "vaccination_history": ("tiêm chủng", "tiêm vắc-xin", "tiêm vaccine", "tiêm phòng"),
    "development_history": ("biết lẫy", "biết ngồi", "biết đi", "biết nói", "chậm phát triển"),
    "surgical_history": ("phẫu thuật", "gây mê", "mổ "),
    "trauma_course": ("tai nạn", "chấn thương", "ngã "),
    "wound_status": ("vết mổ", "vết thương", "vết khâu"),
    "obstetric_history": ("sản khoa", "mang thai", "para", "sinh mổ", "sinh thường"),
    "menstrual_history": ("kinh nguyệt", "kinh cuối", "chu kỳ kinh"),
    "pregnancy_progress": ("thai kỳ", "khám thai", "siêu âm thai"),
    "labor_progress": ("chuyển dạ", "cơn co", "cổ tử cung", "vỡ ối"),
    "gynecologic_exam": ("khám phụ khoa", "cổ tử cung", "âm đạo", "tử cung", "phần phụ"),
    "contraception_history": ("tránh thai", "đặt vòng", "thuốc tránh thai"),
    "ent_exam": ("tai ", "mũi ", "họng", "amidan", "màng nhĩ"),
    "hearing_test": ("thính lực", "nghe kém", "đo thính lực"),
    "endoscopy": ("nội soi",),
    "visual_acuity": ("thị lực",),
    "intraocular_pressure": ("nhãn áp",),
    "eye_exam": ("đáy mắt", "kết mạc", "giác mạc", "đồng tử"),
    "dental_exam": ("răng", "lợi", "khớp thái dương hàm"),
    "dental_history": ("trám răng", "nhổ răng", "chỉnh nha", "răng sâu"),
    "skin_lesions": ("tổn thương da", "nốt", "mụn", "mảng đỏ", "ban da"),
    "dermoscopy": ("soi da", "dermoscopy"),
    "skin_history": ("bệnh da", "ngứa", "mề đay"),
    "psychiatric_history": ("tâm thần", "trầm cảm", "lo âu", "ảo giác"),
    "mental_status_exam": ("ý thức", "cảm xúc", "tư duy", "hành vi"),
    "risk_assessment": ("tự sát", "hung hấn", "nguy cơ"),
    "neurologic_exam": ("phản xạ", "cảm giác", "vận động", "dấu hiệu thần kinh"),
    "consciousness_scale": ("glasgow", "tri giác", "hôn mê"),
    "cranial_nerves": ("dây thần kinh sọ",),
    "cardiovascular_exam": ("mỏm tim", "tiếng tim", "tĩnh mạch cổ", "phù "),
    "heart_sounds": ("âm thổi", "tiếng tim"),
    "vascular_exam": ("mạch quay", "mạch mu chân", "mạch chày"),
    "respiratory_exam": ("lồng ngực", "rung thanh", "gõ phổi"),
    "lung_auscultation": ("ran ẩm", "ran nổ", "nghe phổi", "rhonchi"),
    "dyspnea_assessment": ("khó thở", "mmrc"),
    "abdominal_exam": ("khám bụng", "chướng bụng", "ấn đau", "đề kháng"),
    "digestive_symptoms": ("đau bụng", "buồn nôn", "nôn", "tiêu chảy", "chán ăn"),
    "liver_spleen": ("gan ", "lách "),
    "renal_history": ("bệnh thận", "sỏi thận", "tiết niệu", "viêm cầu thận"),
    "urological_exam": ("cầu bàng quang", "niệu quản", "tiểu buốt", "tiểu rắt"),
    "urine_output": ("nước tiểu", "creatinin", "egfr"),
    "endocrine_history": ("đái tháo đường", "tuyến giáp", "nội tiết"),
    "metabolic_syndrome": ("vòng bụng", "rối loạn lipid", "hội chứng chuyển hóa"),
    "glycemic_control": ("hba1c", "glucose", "đường huyết"),
    "joint_exam": ("khớp", "sưng đau"),
    "spine_exam": ("cột sống", "cong vẹo"),
    "functional_limitation": ("hạn chế vận động", "sinh hoạt"),
    "exposure_history": ("tiếp xúc", "dịch tễ", "vùng dịch"),
    "fever_pattern": ("sốt",),
    "rash_exam": ("ban ", "phát ban"),
    "tumor_history": ("ung thư", "khối u", "hóa trị", "xạ trị"),
    "performance_status": ("ecog", "thể trạng"),
    "lymph_nodes": ("hạch",),
    "cancer_staging": ("tnm", "giai đoạn"),
    "bleeding_signs": ("chảy máu", "xuất huyết", "chấm xuất huyết"),
    "transfusion_history": ("truyền máu",),
    "spleen_lymph": ("lách", "hạch"),
    "admission_condition": ("lúc vào", "vào viện", "huyết áp"),
    "vital_signs_monitoring": ("sinh hiệu", "mạch", "huyết áp", "spo2"),
    "resuscitation": ("hồi sức", "thở oxy", "dịch truyền", "vận mạch"),
    "glasgow_score": ("glasgow", "gcs"),
    "functional_assessment": ("barthel", "chức năng", "sinh hoạt"),
    "pain_assessment": ("đau", "vas"),
    "rehabilitation_plan": ("phục hồi chức năng", "vật lý trị liệu"),
    "four_examinations": ("tứ chẩn", "vọng", "văn", "vấn", "thiết"),
    "tongue_pulse": ("chất lưỡi", "mạch", "rêu lưỡi"),
    "syndrome_differentiation": ("biện chứng", "thể bệnh", "y học cổ truyền"),
    "gestational_age": ("tuổi thai", "tuần tuổi"),
    "delivery_history": ("sinh thường", "sinh mổ", "ngạt", "hồi sức sau sinh"),
    "birth_weight": ("cân nặng lúc sinh", "lúc sinh"),
    "neonatal_reflexes": ("phản xạ", "moro", "bú mút"),
    "jaundice": ("vàng da", "bilirubin"),
    "allergy_history_detail": ("dị ứng", "dị nguyên", "mề đay", "sốc phản vệ"),
    "allergen_exposure": ("tiếp xúc", "dị nguyên", "thức ăn"),
    "allergy_tests": ("test lẩy da", "ige", "xét nghiệm dị ứng"),
    "tb_exposure": ("tiếp xúc lao", "lao phổi", "nguồn lây"),
    "tb_treatment_history": ("điều trị lao", "phác đồ lao"),
    "sputum_test": ("đờm", "afb", "xpert"),
    "geriatric_syndrome": ("sa sút trí tuệ", "són tiểu", "loét", "suy yếu"),
    "cognitive_assessment": ("mmse", "mini-cog", "nhận thức"),
    "fall_risk": ("té ngã", "ngã "),
    "polypharmacy": ("đa dược", "nhiều thuốc"),
    "burn_cause": ("bỏng",),
    "burn_area": ("diện tích bỏng", "quy tắc 9"),
    "burn_depth": ("độ sâu", "bỏng độ"),
    "trauma_history": ("tai nạn", "chấn thương", "ngã "),
    "fracture_exam": ("gãy xương", "biến dạng", "sưng nề", "điểm đau chói"),
    "neurovascular_exam": ("mạch mu chân", "mạch quay", "cảm giác", "vận động ngón"),
}


def _extract_specialty_fields(
    utterances: Sequence[Utterance],
    template: TemplateSummary,
) -> Dict[str, Optional[GroundedEntity]]:
    result: Dict[str, Optional[GroundedEntity]] = {}
    for field in template.add_on_fields:
        keywords = _SPECIALTY_RULES.get(field.key)
        entity: Optional[GroundedEntity] = None
        if keywords:
            for u in utterances:
                if _is_question_like(u.text):
                    continue
                lower = u.text.lower()
                if any(keyword in lower for keyword in keywords):
                    entity = _entity(u)
                    break
        result[field.key] = entity
    return result


def mock_extract(request: ExtractRequest, template: TemplateSummary) -> ExtractedMedicalRecord:
    """Deterministic, offline, heuristic extraction for demo and tests."""
    utterances = request.utterances
    raw: Dict[str, Any] = {
        "demographics": _parse_demographics(utterances).model_dump(),
        "chief_complaint": _extract_chief_complaint(utterances),
        "history_of_present_illness": _extract_hpi(utterances),
        "past_medical_history": _extract_past_history(utterances),
        "allergies": _extract_allergies(utterances),
        "current_meds": _extract_current_meds(utterances),
        "clinical_examination": _extract_clinical_exam(utterances),
        "suggested_icd10": _extract_icd10(utterances),
        "specialty_fields": _extract_specialty_fields(utterances, template),
    }
    return normalize_extracted_record(raw, template)


# Typed values are read from the cited text, independently of model output.
_NUMBER = r"(\d{1,3}(?:[.,]\d{1,3})?)"
_MEASUREMENT_PATTERNS = {
    "age": r"\b(\d{1,3})\s*tuổi\b",
    "weight_kg": rf"\b{_NUMBER}\s*(?:kg\b|ki[- ]?lô\b|cân\b)",
    "height_cm": rf"\b{_NUMBER}\s*(?:cm\b|xen[- ]?ti[- ]?mét\b)",
    "serum_creatinine_mg_dl": rf"\bcreatinin(?:e)?\b[^\d.!?;]{{0,25}}{_NUMBER}\s*mg\s*/\s*dl\b",
    "pulse": r"\bmạch\s*(?:là\s*)?[:=]?\s*(\d{1,3})\b",
    "temperature": rf"\b(?:nhiệt độ|sốt)\s*(?:là\s*)?[:=]?\s*{_NUMBER}\s*(?:°\s*c|độ(?:\s*c)?\b)",
    "blood_pressure": r"\bhuyết áp\s*(?:là\s*)?[:=]?\s*(\d{2,3})\s*(?:/|trên)\s*(\d{2,3})\b",
    "respiratory_rate": r"\bnhịp thở\s*(?:là\s*)?[:=]?\s*(\d{1,3})\b",
}
_BIRTH_DATE = re.compile(r"\bsinh\s+(?:ngày\s+)?(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", re.IGNORECASE)
_SEX = re.compile(
    r"\b(?:giới(?: tính)?\s*(?:là\s*|:\s*)?|bệnh nhân\s+|tôi là\s+|tuổi,\s*)(nam|nữ)\b",
    re.IGNORECASE,
)
_DENIES_ALLERGY = re.compile(r"\b(?:không|chưa)\s+(?:(?:bị|có|ghi nhận|từng|thấy|tiền sử)\s+)*dị ứng\b", re.IGNORECASE)
_SENTENCE_BOUNDARY = re.compile(r"[;!?]|\.(?!\d)")
_SAFETY_CLAUSES = {
    "allergies": re.compile(r"\bdị ứng\s+(?:(?:thuốc|với)\s+)*(.+)", re.IGNORECASE),
    "current_meds": re.compile(r"\b(?:đang|hiện)\s+(?:uống|dùng)\s+(?:thuốc\s+)?(.+)", re.IGNORECASE),
}


def _is_section_question(text: str) -> bool:
    # PhoWhisper can end spoken questions with a period and misread "chị" as "chỉ".
    if not text.rstrip().endswith("?") and _DENIES_ALLERGY.search(text) and re.match(
        r"^\s*(?:dạ[ ,]+)?(?:(?:tôi|em|cháu|bệnh nhân)\s+)?(?:không|chưa)\b",
        text,
        re.IGNORECASE,
    ):
        return False
    return _is_question_like(text) or bool(re.search(
        r"\b(?:ở đâu|lúc nào|như thế nào|hay đau thành)\b"
        r"|\bkhông\s+(?:ạ|chị|chỉ|anh|bác|cô|em|nhỉ|hả)\s*[.!?]*$",
        text.strip(),
        re.IGNORECASE,
    ))


def _section_value(key: str, quote: str) -> Optional[str]:
    """Use the cited words directly, converting only known measurements and choices."""
    if key == "sex":
        match = _SEX.search(quote)
        return {"nam": "M", "nữ": "F"}[match[1].lower()] if match else None
    if key == "dob":
        match = _BIRTH_DATE.search(quote)
        if not match:
            return None
        day, month, year = map(int, match.groups())
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    if key in _SAFETY_CLAUSES:
        match = _SAFETY_CLAUSES[key].search(quote)
        if not match:
            return None
        return re.split(
            r"[,;!?]|\.(?!\d)|\b(?:nhưng|trước đây|đã ngừng|đã dừng|đang uống|đang dùng)\b",
            match[1],
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip()
    if key in _MEASUREMENT_PATTERNS:
        match = re.search(_MEASUREMENT_PATTERNS[key], quote, re.IGNORECASE)
        if not match:
            return None
        if key == "blood_pressure":
            return f"{match[1]}/{match[2]}"
        value = match[1].replace(",", ".")
        if key == "age" and int(value) > 120:
            return None
        if key != "age" and float(value) <= 0:
            return None
        return value
    return quote.strip()


def normalize_section_record(
    raw: Dict[str, Any], template: TemplateSummary, utterances: Sequence[Utterance]
) -> ExtractedSectionRecord:
    """Accept only extractable fields supported by an actual assertion in the transcript."""
    raw_fields = raw.get("fields")
    if isinstance(raw_fields, list):
        grouped: Dict[str, Any] = {}
        for item in raw_fields:
            if not isinstance(item, dict) or not isinstance(item.get("field"), str):
                raise ExtractorError("Local LLM trả về 'fields' sai cấu trúc. Mỗi trích dẫn phải có mã trường.")
            grouped.setdefault(item["field"], []).append(item)
        raw_fields = grouped
    if not isinstance(raw_fields, dict):
        raise ExtractorError("Local LLM trả về 'fields' sai cấu trúc. Cần trích dẫn gắn với mã trường.")
    utterance_map = {u.utterance_id: u for u in utterances}
    fields: Dict[str, GroundedEntity | List[GroundedEntity]] = {}
    for section in template.form_sections:
        for field in section.fields:
            item = raw_fields.get(field.key)
            if not field.extract or item is None:
                continue
            candidates = item if isinstance(item, list) else [item]
            verified_values: List[GroundedEntity] = []
            for candidate in candidates:
                if not isinstance(candidate, dict):
                    continue
                quote = candidate.get("quote")
                utterance_id = candidate.get("utterance_id")
                if not isinstance(quote, str) or not isinstance(utterance_id, str):
                    continue
                if normalize_quote_text(quote).strip(".!? ,…") in {"", "tôi", "em", "cháu", "bác", "dạ"}:
                    continue
                utterance = utterance_map.get(utterance_id)
                if not utterance or _is_section_question(quote):
                    continue
                if _is_section_question(utterance.text):
                    continue
                if field.key == "allergies" and _DENIES_ALLERGY.search(utterance.text):
                    continue
                if field.key == "allergy_denial" and not _DENIES_ALLERGY.search(quote):
                    continue
                if field.key == "current_meds" and re.search(
                    r"\b(?:không|chưa|ngừng|dừng|từng|sẽ)\s+(?:còn\s+|đang\s+)?(?:uống|dùng)\b", utterance.text, re.IGNORECASE
                ):
                    continue
                value = _section_value(field.key, quote)
                if not value:
                    continue
                entity = verify_grounded_entity(
                    GroundedEntity(value=value, quote=quote, utterance_id=utterance_id), utterance_map
                )
                if entity and entity.verified and not any(
                    normalize_quote_text(previous.value) == normalize_quote_text(value) for previous in verified_values
                ):
                    verified_values.append(entity)
            if verified_values:
                fields[field.key] = verified_values if field.kind == "list" else verified_values[0]
    return ExtractedSectionRecord(template_id=template.template_id, template_name=template.name, fields=fields)


def _mock_section_fields(utterances: Sequence[Utterance]) -> Dict[str, Any]:
    """Reuse the demo extractor for fields with explicit cues in sample dialogues."""
    statements = [u for u in utterances if not _is_section_question(u.text)]
    history = _extract_past_history(statements)
    complaint = _extract_chief_complaint(utterances)
    if not complaint or _is_section_question(complaint.quote):
        complaint = next((
            _entity(u)
            for u in statements
            if u.speaker != "BS" and re.search(
                r"\b(?:bị|hay|thấy|đang)\s+(?:đau|ho|sốt|chóng mặt|khó thở|mệt|buồn nôn)\b",
                u.text,
                re.IGNORECASE,
            )
        ), None)
    hpi = _extract_hpi(statements)
    if not hpi and complaint and re.search(r"\b(?:ngày|tuần|tháng)\s+nay\b", complaint.quote, re.IGNORECASE):
        hpi = complaint
    fields = {
        "chief_complaint": complaint.model_dump() if complaint else None,
        "history_of_present_illness": hpi.model_dump() if hpi else None,
        "personal_history": history[0].model_dump() if history else None,
        "allergies": [entity.model_dump() for entity in _extract_allergies(utterances)],
        "current_meds": [entity.model_dump() for entity in _extract_current_meds(utterances)],
    }
    for utterance in statements:
        for quote in _SENTENCE_BOUNDARY.split(utterance.text):
            quote = quote.strip()
            if not quote:
                continue
            citation = {"quote": quote, "utterance_id": utterance.utterance_id}
            for key in (*_MEASUREMENT_PATTERNS, "sex", "dob"):
                if key not in fields and _section_value(key, quote) is not None:
                    fields[key] = citation
            if _DENIES_ALLERGY.search(quote):
                fields.setdefault("allergy_denial", citation)
            if utterance.speaker != "BN":
                if re.search(r"\b(?:khám phổi|nghe phổi|phổi (?:có|thông khí|không có))\b", quote, re.IGNORECASE):
                    fields.setdefault("respiratory_exam", citation)
                if re.search(r"\b(?:bụng mềm|khám bụng ghi nhận|ấn đau vùng bụng)\b", quote, re.IGNORECASE):
                    fields.setdefault("digestive_exam", citation)
    return {"fields": fields}


# ---------------------------------------------------------------------------
# 6. Public entry point
# ---------------------------------------------------------------------------
def extract_medical_record(
    request: ExtractRequest,
    template: TemplateSummary,
    *,
    mode: Optional[str] = None,
    llm_callable: Optional[Callable[[str, str], str]] = None,
) -> ExtractedMedicalRecord | ExtractedSectionRecord:
    """Extract a structured, quote-verified medical record for ``template``.

    ``mode`` defaults to ``settings.llm_mode`` ("mock" or "local"). Tests may
    inject ``llm_callable(system_prompt, user_prompt) -> str`` to simulate the
    local LLM without network access.
    """
    selected_mode = (mode or settings.llm_mode or "mock").strip().lower()

    if selected_mode == "mock" and llm_callable is None:
        if template.form_sections:
            raw = _mock_section_fields(request.utterances)
            return normalize_section_record(raw, template, request.utterances)
        record = mock_extract(request, template)
    elif llm_callable is not None or selected_mode == "local":
        system_prompt = build_system_prompt(template)
        user_prompt = build_user_prompt(template, request.utterances)
        if llm_callable is not None:
            content = llm_callable(system_prompt, user_prompt)
        elif template.form_sections:
            content = call_local_llm(
                system_prompt, user_prompt, response_schema=_section_response_schema(template, request.utterances)
            )
        else:
            content = call_local_llm(system_prompt, user_prompt)
        parsed = parse_llm_json(content)
        if template.form_sections:
            return normalize_section_record(parsed, template, request.utterances)
        record = normalize_extracted_record(_recover_list_fields(parsed, request.utterances), template)
    else:
        raise ExtractorError(f"LLM_MODE không hợp lệ: '{selected_mode}' (chỉ hỗ trợ 'mock' hoặc 'local').")

    # Non-negotiable: every grounded entity is re-verified against the raw transcript.
    return verify_quotes(record, request.utterances)
