"""Physical quantity parsing, unit normalization and comparison.

Supported: mg/g/kg (mass), ml/L (volume), count/pieces units.
- Unparseable input -> REVIEW (insufficient evidence, never compared).
- Incompatible unit kinds (e.g. declared grams vs measured millilitres) ->
  FAIL: a conclusive, categorical mismatch that can never reconcile. This is
  a measurement-stage failure, not a legal-tolerance judgement.
- Comparable values -> REVIEW with normalized numbers: without a configured
  commodity-specific tolerance/MPE no numeric difference is ever declared a
  legal violation ("manual verification required").
"""
import re

MASS = {"mg": 0.001, "g": 1.0, "kg": 1000.0}
VOLUME = {"ml": 1.0, "l": 1000.0, "litre": 1000.0, "litres": 1000.0}
COUNT = {"pc": 1.0, "pcs": 1.0, "piece": 1.0, "pieces": 1.0, "packet": 1.0,
         "packets": 1.0, "pack": 1.0, "packs": 1.0, "no": 1.0, "nos": 1.0,
         "number": 1.0, "numbers": 1.0, "count": 1.0}

BASE = {"mass": ("g", MASS), "volume": ("ml", VOLUME), "count": ("pcs", COUNT)}


def parse_quantity(raw):
    """Parse strings like '500 g', '0.5kg', '1 L', '2 packets', '1000'.
    Returns (value: float|None, unit: str|None). Bare numbers -> unit None
    (treated as count at comparison time)."""
    if raw is None:
        return None, None
    s = str(raw).strip().lower().replace(",", "")
    if not s:
        return None, None
    m = re.match(r"^([\d.]+)\s*([a-z]*)\.?$", s)
    if not m:
        return None, None
    try:
        value = float(m.group(1))
    except Exception:
        return None, None
    unit = (m.group(2) or "").strip() or None
    return value, unit


def normalize(value, unit):
    """Convert to base unit. Returns (base_value, base_unit, kind) where kind
    is mass/volume/count/none. Unknown units -> kind 'unknown' (not comparable)."""
    if value is None:
        return None, None, "none"
    u = (unit or "").strip().lower()
    if not u:
        return value, "pcs", "count"  # bare number means count/number
    for kind, (base, table) in BASE.items():
        if u in table:
            return value * table[u], base, kind
    return value, u, "unknown"


def compare_quantities(declared_raw, actual_raw):
    """Compare declared vs measured quantities with unit normalization.

    Returns dict with declared/actual values+units, normalized values,
    absolute/percentage differences, compatibility flag, REVIEW status and
    a note. Never declares a legal violation (no tolerance configured).
    """
    dv, du = parse_quantity(declared_raw)
    av, au = parse_quantity(actual_raw)
    if dv is None or av is None:
        return {"declared_value": dv, "declared_unit": du,
                "actual_value": av, "actual_unit": au,
                "normalized_declared_value": None,
                "normalized_actual_value": None, "base_unit": None,
                "absolute_difference": None, "percentage_difference": None,
                "compatible": False, "status": "REVIEW",
                "note": "Unparseable quantity input — enter numbers with units "
                        "(e.g. '500 g', '1 L'). Manual verification required."}
    nd, base, kind_d = normalize(dv, du)
    na, _, kind_a = normalize(av, au)
    if kind_d != kind_a or kind_d in ("unknown", "none"):
        # Both kinds known but different -> conclusive categorical mismatch.
        # Anything involving an unrecognized unit stays REVIEW (may be an OCR
        # typo, not proof of anything).
        if kind_d in ("mass", "volume", "count") and kind_a in ("mass", "volume", "count"):
            return {"declared_value": dv, "declared_unit": du,
                    "actual_value": av, "actual_unit": au,
                    "normalized_declared_value": None,
                    "normalized_actual_value": None, "base_unit": None,
                    "absolute_difference": None, "percentage_difference": None,
                    "compatible": False, "status": "FAIL",
                    "note": f"Incompatible units ('{du or '—'}' vs '{au or '—'}') — "
                            "declared and measured quantities can never reconcile. "
                            "Officer review required."}
        return {"declared_value": dv, "declared_unit": du,
                "actual_value": av, "actual_unit": au,
                "normalized_declared_value": None,
                "normalized_actual_value": None, "base_unit": None,
                "absolute_difference": None, "percentage_difference": None,
                "compatible": False, "status": "REVIEW",
                "note": f"Unrecognized unit ('{du or '—'}' vs '{au or '—'}') — "
                        "cannot compare numerically. Manual verification required."}
    diff = abs(na - nd)
    pct = (diff / nd * 100.0) if nd else None
    return {"declared_value": dv, "declared_unit": du,
            "actual_value": av, "actual_unit": au,
            "normalized_declared_value": round(nd, 4),
            "normalized_actual_value": round(na, 4), "base_unit": base,
            "absolute_difference": round(diff, 4),
            "percentage_difference": round(pct, 2) if pct is not None else None,
            "compatible": True, "status": "REVIEW",
            "note": "No configured commodity tolerance/MPE — "
                    "manual verification required; not a legal violation."}
