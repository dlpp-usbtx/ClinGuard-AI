"""Appendix XXVIII templates in official catalogue order."""

from clinguard.knowledge.internal_medicine_template import INTERNAL_MEDICINE_TEMPLATE

from .inpatient import INPATIENT_TEMPLATES
from .ophthalmology import OPHTHALMOLOGY_TEMPLATES
from .outpatient import OUTPATIENT_TEMPLATES
from .rehabilitation import REHABILITATION_TEMPLATES


OFFICIAL_RECORD_TEMPLATES = (
    INTERNAL_MEDICINE_TEMPLATE,
    *INPATIENT_TEMPLATES,
    *OUTPATIENT_TEMPLATES,
    *OPHTHALMOLOGY_TEMPLATES,
    *REHABILITATION_TEMPLATES,
)
