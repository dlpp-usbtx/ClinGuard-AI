"""In-memory representation of the static ``knowledge`` schema.

The safety engine only depends on this object, so it can be built either from
PostgreSQL (``KnowledgeBase.from_db``) or from the canonical seed dataset
(``KnowledgeBase.from_seed``) for unit tests and first-run demo.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from clinguard.knowledge.seed_data import CROSS_ALLERGIES, DRUGS, DRUG_BRANDS, DRUG_INTERACTIONS


# ---------------------------------------------------------------------------
# Text normalisation helpers
# ---------------------------------------------------------------------------
def strip_accents(text: str) -> str:
    """Lower-case, remove Vietnamese diacritics, collapse whitespace."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFD", text)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    without_marks = without_marks.replace("đ", "d").replace("Đ", "D")
    return re.sub(r"\s+", " ", without_marks).strip().lower()


def normalize_key(text: Optional[str]) -> str:
    return strip_accents(text or "")


def _contains_term(normalized_text: str, normalized_term: str) -> bool:
    """Whole-token (word boundary) containment on already-normalized text."""
    if not normalized_term:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(normalized_term) + r"(?![a-z0-9])"
    return re.search(pattern, normalized_text) is not None


# ---------------------------------------------------------------------------
# Knowledge records
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DrugInfo:
    generic_name: str
    allergy_class: Optional[str]
    pediatric_mg_kg_day: Optional[float]
    max_adult_mg_day: Optional[float]
    renal_crcl_threshold: Optional[float]
    renal_adjust_note: Optional[str]


@dataclass(frozen=True)
class InteractionInfo:
    drug_a: str
    drug_b: str
    severity: str
    description: str
    recommendation: Optional[str]


@dataclass(frozen=True)
class CrossAllergyInfo:
    patient_allergy_term: str
    blocked_class: str
    severity: str


def _primary_ingredient(generic_name: str) -> str:
    """'Amoxicillin/Clavulanic acid' -> 'Amoxicillin' (primary active moiety)."""
    first = re.split(r"[/+]", generic_name or "", maxsplit=1)[0]
    return first.strip() or (generic_name or "").strip()


_STRENGTH_SUFFIX_RE = re.compile(
    r"\s*\d+(?:[.,]\d+)?\s*(?:mg|mcg|g|ml|iu|%)"
    r"(?:\s*/\s*\d+(?:[.,]\d+)?\s*(?:mg|mcg|g|ml))?\s*$",
    re.IGNORECASE,
)


def _brand_root(brand_key: str) -> str:
    """'augmentin 625mg' -> 'augmentin' (strip trailing strength/unit)."""
    return _STRENGTH_SUFFIX_RE.sub("", brand_key).strip()


class KnowledgeBase:
    """Resolved static knowledge used by the deterministic safety engine."""

    def __init__(
        self,
        drugs: Sequence[DrugInfo],
        brands: Iterable[Tuple[str, str]],
        interactions: Sequence[InteractionInfo],
        cross_allergies: Sequence[CrossAllergyInfo],
    ) -> None:
        self.drugs: Dict[str, DrugInfo] = {d.generic_name: d for d in drugs}
        self._drug_by_key: Dict[str, str] = {normalize_key(name): name for name in self.drugs}
        self.brands: Dict[str, str] = {}
        for brand_name, generic_name in brands:
            if generic_name not in self.drugs or not brand_name:
                continue
            brand_key = normalize_key(brand_name)
            self.brands[brand_key] = generic_name
            # Also index the brand without its strength ("Augmentin" for
            # "Augmentin 625mg") so free-text entry such as "augmentin 625 mg"
            # still resolves to the right generic.
            root = _brand_root(brand_key)
            if root:
                self.brands.setdefault(root, generic_name)

        self.interactions: Dict[Tuple[str, str], InteractionInfo] = {}
        for item in interactions:
            self.interactions[self._pair_key(item.drug_a, item.drug_b)] = item

        self.cross_allergies: List[CrossAllergyInfo] = list(cross_allergies)

        # Alias index for finding drug names inside free text (e.g. current meds).
        aliases: Dict[str, str] = {}
        for drug in drugs:
            generic = drug.generic_name
            aliases.setdefault(normalize_key(generic), generic)
            primary = _primary_ingredient(generic)
            if primary:
                aliases.setdefault(normalize_key(primary), generic)
        for brand_key, generic in self.brands.items():
            aliases.setdefault(brand_key, generic)
        # Longest alias first so "amoxicillin/clavulanic acid" wins over "amoxicillin".
        self._aliases: List[Tuple[str, str]] = sorted(aliases.items(), key=lambda kv: len(kv[0]), reverse=True)

    # -- constructors -------------------------------------------------------
    @classmethod
    def from_seed(cls) -> "KnowledgeBase":
        drugs = [DrugInfo(**row) for row in DRUGS]
        brands = [(row["brand_name"], row["generic_name"]) for row in DRUG_BRANDS]
        interactions = [
            InteractionInfo(
                drug_a=row["drug_a"],
                drug_b=row["drug_b"],
                severity=row["severity"],
                description=row["description"],
                recommendation=row.get("recommendation"),
            )
            for row in DRUG_INTERACTIONS
        ]
        cross = [CrossAllergyInfo(**row) for row in CROSS_ALLERGIES]
        return cls(drugs, brands, interactions, cross)

    @classmethod
    def from_db(cls, session) -> "KnowledgeBase":
        """Load the knowledge schema from PostgreSQL using an open Session."""
        from sqlalchemy import select

        from clinguard.core.models import CrossAllergy, Drug, DrugBrand, DrugInteraction

        drug_rows = session.scalars(select(Drug)).all()
        drugs = [
            DrugInfo(
                generic_name=row.generic_name,
                allergy_class=row.allergy_class,
                pediatric_mg_kg_day=row.pediatric_mg_kg_day,
                max_adult_mg_day=row.max_adult_mg_day,
                renal_crcl_threshold=row.renal_crcl_threshold,
                renal_adjust_note=row.renal_adjust_note,
            )
            for row in drug_rows
        ]
        brand_rows = session.scalars(select(DrugBrand)).all()
        brands = [(row.brand_name, row.generic_name) for row in brand_rows]
        interaction_rows = session.scalars(select(DrugInteraction)).all()
        interactions = [
            InteractionInfo(
                drug_a=row.drug_a,
                drug_b=row.drug_b,
                severity=row.severity,
                description=row.description,
                recommendation=row.recommendation,
            )
            for row in interaction_rows
        ]
        cross_rows = session.scalars(select(CrossAllergy)).all()
        cross = [
            CrossAllergyInfo(
                patient_allergy_term=row.patient_allergy_term,
                blocked_class=row.blocked_class,
                severity=row.severity,
            )
            for row in cross_rows
        ]
        return cls(drugs, brands, interactions, cross)

    # -- resolution helpers -------------------------------------------------
    @staticmethod
    def _pair_key(drug_a: str, drug_b: str) -> Tuple[str, str]:
        a, b = normalize_key(drug_a), normalize_key(drug_b)
        return (a, b) if a <= b else (b, a)

    def primary_ingredient(self, generic_name: str) -> str:
        canonical = self._drug_by_key.get(normalize_key(generic_name), generic_name)
        return _primary_ingredient(canonical)

    def primary_key(self, generic_name: str) -> str:
        return normalize_key(self.primary_ingredient(generic_name))

    def find_generic_in_text(self, text: Optional[str]) -> Optional[str]:
        """Return the canonical generic_name mentioned in free text, if any."""
        normalized = strip_accents(text or "")
        if not normalized:
            return None
        for alias, generic in self._aliases:
            if _contains_term(normalized, alias):
                return generic
        return None

    def resolve_order(self, brand_name: Optional[str], generic_name: Optional[str]) -> Optional[str]:
        """Resolve an order line to a canonical generic name in the KB.

        Brand names take precedence (they identify the exact product, e.g.
        'Augmentin 625mg' -> Amoxicillin/Clavulanic acid); otherwise fall back
        to the supplied generic name. Returns ``None`` for unknown drugs.
        """
        brand_key = normalize_key(brand_name)
        if brand_key:
            if brand_key in self.brands:
                return self.brands[brand_key]
            found = self.find_generic_in_text(brand_name)
            if found:
                return found
        generic_key = normalize_key(generic_name)
        if generic_key:
            if generic_key in self._drug_by_key:
                return self._drug_by_key[generic_key]
            found = self.find_generic_in_text(generic_name)
            if found:
                return found
        return None

    def interactions_for(self, generic_a: str, generic_b: str) -> List[InteractionInfo]:
        info = self.interactions.get(self._pair_key(generic_a, generic_b))
        return [info] if info else []

    def matching_cross_allergies(self, allergy_text: str, allergy_class: Optional[str]) -> List[str]:
        """Return the allergy keywords that block ``allergy_class``.

        A match happens when (a) the patient's allergy text contains a
        ``cross_allergies.patient_allergy_term`` whose ``blocked_class`` equals
        the drug's class, or (b) the class name itself appears in the text.
        """
        class_key = normalize_key(allergy_class)
        if not class_key:
            return []
        text_key = strip_accents(allergy_text or "")
        if not text_key:
            return []
        matched: List[str] = []
        for row in self.cross_allergies:
            term_key = normalize_key(row.patient_allergy_term)
            if normalize_key(row.blocked_class) == class_key and _contains_term(text_key, term_key):
                if row.patient_allergy_term not in matched:
                    matched.append(row.patient_allergy_term)
        if _contains_term(text_key, class_key) and class_key not in [m.lower() for m in matched]:
            matched.append(allergy_class or class_key)
        return matched
