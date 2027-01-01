"""Deterministic 3-tier medication safety guardrail.

Runs exactly five independent rules, in order, using pure Python:

1. CROSS_ALLERGY        (CRITICAL)
2. DUPLICATE_INGREDIENT (CRITICAL)
3. DDI                  (severity from knowledge.drug_interactions)
4. RENAL_DOSE           (WARNING / CRITICAL)  — needs Cockcroft-Gault CrCl
5. WEIGHT_DOSE          (WARNING)             — pediatric mg/kg/day (+/-15 %)
                           and adult maximum daily dose (overdose guard)

No LLM is involved anywhere in this module.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from clinguard.clinical.clinical_calc import calculate_crcl, calculate_weight_dose
from clinguard.core.config import PEDIATRIC_DOSE_TOLERANCE, RENAL_CRITICAL_RATIO
from clinguard.knowledge.knowledge import KnowledgeBase, normalize_key
from clinguard.core.schemas import (
    DrugOrderItem,
    PrescriptionCheckRequest,
    PrescriptionCheckResponse,
    SafetyAlert,
)

MAX_DDI_ALERT = "DDI"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def make_alert_id(rule_type: str, key: str) -> str:
    digest = hashlib.sha256(f"{rule_type}|{key}".encode("utf-8")).hexdigest()[:12].upper()
    return f"ALR-{digest}"


def _build_alert(
    rule_type: str,
    severity: str,
    drugs: Sequence[str],
    message: str,
    *,
    key: str,
    evidence_quote: Optional[str] = None,
    recommendation: Optional[str] = None,
) -> SafetyAlert:
    return SafetyAlert(
        alert_id=make_alert_id(rule_type, key),
        severity=severity,  # type: ignore[arg-type]
        rule_type=rule_type,  # type: ignore[arg-type]
        drug_involved=list(drugs),
        message=message,
        evidence_quote=evidence_quote,
        recommendation=recommendation,
    )


def _display_name(order: DrugOrderItem) -> str:
    brand = (order.brand_name or "").strip()
    generic = (order.generic_name or "").strip()
    return brand or generic or "Thuốc không rõ tên"


def _fmt(value: float) -> str:
    """Compact number formatting for messages: 1000.0 -> '1000', 17.25 -> '17.25'."""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _join_names(names: Sequence[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " và " + names[-1]


@dataclass(frozen=True)
class ResolvedOrder:
    index: int
    order: DrugOrderItem
    generic: Optional[str]          # canonical KB generic name, None if unknown drug
    display_name: str
    primary_label: str              # primary active ingredient label for duplicate grouping
    primary_key: str


def resolve_order(index: int, order: DrugOrderItem, kb: KnowledgeBase) -> ResolvedOrder:
    generic = kb.resolve_order(order.brand_name, order.generic_name)
    if generic:
        primary_label = kb.primary_ingredient(generic)
        primary_key = normalize_key(primary_label)
    else:
        raw = (order.generic_name or order.brand_name or "").strip()
        primary_label = raw.split("/")[0].strip() if raw else "Không xác định"
        primary_key = normalize_key(primary_label) or normalize_key(order.brand_name)
    return ResolvedOrder(
        index=index,
        order=order,
        generic=generic,
        display_name=_display_name(order),
        primary_label=primary_label,
        primary_key=primary_key,
    )


def _drug_for(ro: ResolvedOrder, kb: KnowledgeBase):
    return kb.drugs.get(ro.generic) if ro.generic else None


# ---------------------------------------------------------------------------
# Rule 1 — CROSS_ALLERGY (CRITICAL)
# ---------------------------------------------------------------------------
def check_cross_allergy(
    request: PrescriptionCheckRequest,
    kb: KnowledgeBase,
    resolved: Sequence[ResolvedOrder],
) -> List[SafetyAlert]:
    alerts: List[SafetyAlert] = []
    for ro in resolved:
        drug = _drug_for(ro, kb)
        if drug is None or not drug.allergy_class:
            continue
        for allergy in request.allergies:
            terms = kb.matching_cross_allergies(allergy.value, drug.allergy_class)
            # Also look inside the verbatim quote in case the normalized value
            # is short (e.g. value "Penicillin", quote "dị ứng penicillin").
            if not terms:
                terms = kb.matching_cross_allergies(allergy.quote, drug.allergy_class)
            if not terms:
                continue
            term_text = ", ".join(terms)
            message = (
                f"Nguy cơ dị ứng chéo: {ro.display_name} ({ro.generic}) thuộc nhóm "
                f"'{drug.allergy_class}' có thể gây phản ứng ở bệnh nhân có tiền sử dị ứng "
                f"'{allergy.value}' (khớp từ khóa: {term_text})."
            )
            recommendation = (
                "Không sử dụng nhóm thuốc này khi có lựa chọn thay thế an toàn hơn. "
                "Nếu thực sự cần thiết, phải hội chẩn chuyên khoa và ghi đè kèm lý do chuyên môn."
            )
            key = f"{ro.index}|{ro.generic}|{allergy.value}|{allergy.utterance_id}"
            alerts.append(
                _build_alert(
                    "CROSS_ALLERGY",
                    "CRITICAL",
                    [ro.display_name],
                    message,
                    key=key,
                    evidence_quote=allergy.quote,
                    recommendation=recommendation,
                )
            )
    return alerts


# ---------------------------------------------------------------------------
# Rule 2 — DUPLICATE_INGREDIENT (CRITICAL)
# ---------------------------------------------------------------------------
def check_duplicate_ingredient(resolved: Sequence[ResolvedOrder]) -> List[SafetyAlert]:
    alerts: List[SafetyAlert] = []
    groups: Dict[str, List[ResolvedOrder]] = {}
    for ro in resolved:
        if not ro.primary_key:
            continue
        groups.setdefault(ro.primary_key, []).append(ro)
    for key, group in groups.items():
        if len(group) < 2:
            continue
        names = [ro.display_name for ro in group]
        label = group[0].primary_label
        message = (
            f"Trùng hoạt chất {label}: {_join_names(names)} cùng chứa hoạt chất {label} "
            f"({len(group)} thuốc trong đơn)."
        )
        recommendation = (
            "Chỉ giữ lại một chế phẩm chứa hoạt chất này; nếu các thuốc có thành phần "
            "khác nhau (ví dụ phối hợp), kiểm tra tổng liều từng hoạt chất để tránh quá liều."
        )
        alerts.append(
            _build_alert(
                "DUPLICATE_INGREDIENT",
                "CRITICAL",
                names,
                message,
                key=key,
                recommendation=recommendation,
            )
        )
    return alerts


# ---------------------------------------------------------------------------
# Rule 3 — DDI
# ---------------------------------------------------------------------------
def check_ddi(
    request: PrescriptionCheckRequest,
    kb: KnowledgeBase,
    resolved: Sequence[ResolvedOrder],
) -> List[SafetyAlert]:
    alerts: List[SafetyAlert] = []

    order_entries: List[Tuple[str, str]] = [
        (ro.generic, ro.display_name) for ro in resolved if ro.generic is not None
    ]
    current_entries: List[Tuple[str, str]] = []
    for med in request.current_meds:
        generic = kb.find_generic_in_text(med.value)
        if generic:
            current_entries.append((generic, med.value.strip() or generic))

    checked_pairs = set()

    def consider(generic_a: str, display_a: str, generic_b: str, display_b: str) -> None:
        if normalize_key(generic_a) == normalize_key(generic_b):
            return
        pair_key = tuple(sorted((normalize_key(generic_a), normalize_key(generic_b))))
        if pair_key in checked_pairs:
            return
        infos = kb.interactions_for(generic_a, generic_b)
        if not infos:
            return
        checked_pairs.add(pair_key)
        info = infos[0]
        sev = info.severity if info.severity in ("INFO", "WARNING", "CRITICAL") else "WARNING"
        alerts.append(
            _build_alert(
                MAX_DDI_ALERT,
                sev,
                [display_a, display_b],
                info.description,
                recommendation=info.recommendation,
                key="|".join(pair_key),
            )
        )

    # order <-> order (all pairs, regardless of input ordering)
    for i in range(len(order_entries)):
        for j in range(i + 1, len(order_entries)):
            consider(order_entries[i][0], order_entries[i][1], order_entries[j][0], order_entries[j][1])
    # order <-> current meds
    for g_order, d_order in order_entries:
        for g_med, d_med in current_entries:
            consider(g_order, d_order, g_med, d_med)
    return alerts


# ---------------------------------------------------------------------------
# Rule 4 — RENAL_DOSE
# ---------------------------------------------------------------------------
def check_renal_dose(
    kb: KnowledgeBase,
    resolved: Sequence[ResolvedOrder],
    crcl_ml_min: Optional[float],
) -> List[SafetyAlert]:
    if crcl_ml_min is None:
        return []
    alerts: List[SafetyAlert] = []
    for ro in resolved:
        drug = _drug_for(ro, kb)
        if drug is None or drug.renal_crcl_threshold is None:
            continue
        threshold = drug.renal_crcl_threshold
        if crcl_ml_min >= threshold:
            continue
        severity = "CRITICAL" if crcl_ml_min < threshold * RENAL_CRITICAL_RATIO else "WARNING"
        note = drug.renal_adjust_note or "Cần giảm liều hoặc giãn khoảng liều theo chức năng thận."
        message = (
            f"Suy giảm chức năng thận: CrCl {_fmt(crcl_ml_min)} ml/phút < ngưỡng "
            f"{_fmt(threshold)} ml/phút của {ro.generic}. Thuốc được kê: {ro.display_name}."
        )
        alerts.append(
            _build_alert(
                "RENAL_DOSE",
                severity,
                [ro.display_name],
                message,
                key=f"{ro.index}|{ro.generic}|{severity}",
                recommendation=note,
            )
        )
    return alerts


# ---------------------------------------------------------------------------
# Rule 5 — WEIGHT_DOSE (pediatric) + adult maximum daily dose
# ---------------------------------------------------------------------------
def check_weight_dose(
    request: PrescriptionCheckRequest,
    kb: KnowledgeBase,
    resolved: Sequence[ResolvedOrder],
) -> List[SafetyAlert]:
    alerts: List[SafetyAlert] = []
    demographics = request.demographics
    age = demographics.age
    weight = demographics.weight_kg

    if age is not None and age < 18:
        # Pediatric: need a valid weight, otherwise the rule cannot be computed
        # and no default is invented.
        if weight is None or weight <= 0:
            return alerts
        for ro in resolved:
            drug = _drug_for(ro, kb)
            if drug is None or drug.pediatric_mg_kg_day is None:
                continue
            recommended = calculate_weight_dose(weight, drug.pediatric_mg_kg_day)
            if recommended is None:
                continue
            dose = ro.order.dose_mg_per_day
            low = recommended * (1.0 - PEDIATRIC_DOSE_TOLERANCE)
            high = recommended * (1.0 + PEDIATRIC_DOSE_TOLERANCE)
            if low - 1e-9 <= dose <= high + 1e-9:
                continue
            direction = "vượt quá" if dose > high else "thấp hơn"
            message = (
                f"Liều {ro.display_name} ({ro.generic}) {_fmt(dose)} mg/ngày {direction} liều "
                f"khuyến cáo theo cân nặng: {_fmt(drug.pediatric_mg_kg_day)} mg/kg/ngày × "
                f"{_fmt(weight)} kg = {_fmt(recommended)} mg/ngày (khoảng chấp nhận "
                f"{low:.1f}–{high:.1f} mg/ngày, sai số ±{int(PEDIATRIC_DOSE_TOLERANCE * 100)}%)."
            )
            recommendation = (
                "Đối chiếu lại liều theo cân nặng và chỉnh liều trước khi kê đơn; "
                "kiểm tra lại cân nặng thực tế của trẻ."
            )
            alerts.append(
                _build_alert(
                    "WEIGHT_DOSE",
                    "WARNING",
                    [ro.display_name],
                    message,
                    key=f"peds|{ro.index}|{ro.generic}|{_fmt(dose)}",
                    recommendation=recommendation,
                )
            )
        return alerts

    if age is not None and age >= 18:
        # Overdose guard for adults using knowledge.drugs.max_adult_mg_day.
        for ro in resolved:
            drug = _drug_for(ro, kb)
            if drug is None or drug.max_adult_mg_day is None:
                continue
            dose = ro.order.dose_mg_per_day
            if dose <= drug.max_adult_mg_day:
                continue
            message = (
                f"Quá liều người lớn: liều {ro.display_name} ({ro.generic}) {_fmt(dose)} mg/ngày "
                f"vượt quá liều tối đa khuyến cáo {_fmt(drug.max_adult_mg_day)} mg/ngày."
            )
            recommendation = (
                f"Giảm liều về tối đa {_fmt(drug.max_adult_mg_day)} mg/ngày (chia liều phù hợp) "
                "và kiểm tra lại tổng liều các thuốc phối hợp."
            )
            alerts.append(
                _build_alert(
                    "WEIGHT_DOSE",
                    "WARNING",
                    [ro.display_name],
                    message,
                    key=f"adult_max|{ro.index}|{ro.generic}|{_fmt(dose)}",
                    recommendation=recommendation,
                )
            )
    return alerts


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def check_prescription(
    request: PrescriptionCheckRequest,
    kb: KnowledgeBase,
) -> PrescriptionCheckResponse:
    """Run all five rules in the mandated order and build the API response."""
    demographics = request.demographics
    crcl = calculate_crcl(
        demographics.age,
        demographics.weight_kg,
        demographics.sex,
        demographics.serum_creatinine_mg_dl,
    )
    resolved = [resolve_order(i, order, kb) for i, order in enumerate(request.orders)]

    alerts: List[SafetyAlert] = []
    alerts.extend(check_cross_allergy(request, kb, resolved))
    alerts.extend(check_duplicate_ingredient(resolved))
    alerts.extend(check_ddi(request, kb, resolved))
    alerts.extend(check_renal_dose(kb, resolved, crcl))
    alerts.extend(check_weight_dose(request, kb, resolved))

    can_print_directly = not any(alert.severity == "CRITICAL" for alert in alerts)
    notes: List[str] = []
    for ro in resolved:
        if ro.generic is None:
            notes.append(f"Chưa nhận diện được {ro.display_name} trong danh mục. Cần kiểm tra thủ công.")
    if demographics.age is None:
        notes.append("Thiếu tuổi bệnh nhân, chưa thể kiểm tra liều theo nhóm tuổi.")
    if crcl is None:
        notes.append("Thiếu dữ liệu để tính CrCl. Chưa thực hiện được rà soát liều theo chức năng thận.")
    if not request.allergies:
        notes.append("Chưa có thông tin dị ứng để đối chiếu.")
    return PrescriptionCheckResponse(
        crcl_ml_min=crcl,
        alerts=alerts,
        review_notes=notes,
        can_print_directly=can_print_directly,
    )
