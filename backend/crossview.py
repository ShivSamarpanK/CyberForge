"""Package-face (multi-view) comparison.

Reuses the Stage-1 extraction pipeline per package view (FRONT/BACK/SIDE):
each side's own OCR lines are structured with the same conservative
extractor, then normalized values are compared across views.

A mismatch is reported as a potential inconsistency for officer review
(status NEEDS REVIEW). It is NEVER an automatic legal violation.
"""
from extraction import extract_fields, field_value, flatten
from quantity import parse_quantity, normalize


FACE_FIELDS = [
    ("net_quantity", "Net Quantity"),
    ("mrp", "MRP"),
    ("product_name", "Product Name"),
    ("manufacturer", "Manufacturer"),
    ("country_of_origin", "Country of Origin"),
]


def _norm_text(s):
    return " ".join(str(s or "").strip().lower().split())


def _norm_number(s):
    try:
        return round(float(str(s).replace(",", "").strip()), 4)
    except Exception:
        return None


def _face_values(side_lines, engine=""):
    """Structured flat values extracted from ONE view's OCR text only.

    Uses the combined-text path (no per-line corpus), so view tags never
    pollute values. Only flat values are needed here — evidence boxes stay
    with the Stage-1 extraction layer and are never rebuilt.
    """
    text = " ".join((ln.get("text") or "") for ln in (side_lines or [])).strip()
    if not text:
        return {}
    rich = extract_fields(text,
                          ocr_meta={"engine": engine, "status": "SUCCESS"})
    return flatten(rich)


def _display(field, flat):
    if field == "net_quantity":
        v = (flat.get("net_quantity", "") + " " + flat.get("net_quantity_unit", "")).strip()
        return v
    return (flat.get(field, "") or "").strip()


def _equal(field, a_flat, b_flat):
    if field == "net_quantity":
        av, au = parse_quantity(f"{a_flat.get('net_quantity','')} {a_flat.get('net_quantity_unit','')}".strip())
        bv, bu = parse_quantity(f"{b_flat.get('net_quantity','')} {b_flat.get('net_quantity_unit','')}".strip())
        if av is None or bv is None:
            return None  # unparseable -> cannot judge
        na, _, ka = normalize(av, au)
        nb, _, kb = normalize(bv, bu)
        if ka != kb or ka in ("unknown", "none"):
            return None
        return abs(na - nb) < 1e-9
    if field == "mrp":
        a, b = _norm_number(a_flat.get("mrp", "")), _norm_number(b_flat.get("mrp", ""))
        if a is None or b is None:
            return None
        return a == b
    a, b = _norm_text(a_flat.get(field, "")), _norm_text(b_flat.get(field, ""))
    if not a or not b:
        return None
    return a == b


def compare_faces(sides):
    """sides: {side_name: {"lines": [...], "engine": str}}.

    Returns {"sides": [...], "fields": [{field, label, values, status}...],
    "compared": int, "conflicts": int} where status is one of
    MATCH | CONFLICT | SINGLE_VIEW | NOT_OBSERVED.
    """
    names = [s for s in ("front", "back", "side") if s in (sides or {})]
    flats = {}
    for s in names:
        info = sides[s] or {}
        flats[s] = _face_values(info.get("lines", []), info.get("engine", ""))
    out_fields, compared, conflicts = [], 0, 0
    for field, label in FACE_FIELDS:
        displays = {s: _display(field, flats[s]) for s in names}
        present = {s: v for s, v in displays.items() if v}
        if not present:
            status = "NOT_OBSERVED"
        elif len(present) == 1:
            status = "SINGLE_VIEW"
        else:
            keys = list(present)
            verdicts = set()
            comparable = False
            for i in range(len(keys)):
                for j in range(i + 1, len(keys)):
                    eq = _equal(field, flats[keys[i]], flats[keys[j]])
                    if eq is None:
                        continue
                    comparable = True
                    verdicts.add(eq)
            if not comparable:
                status = "SINGLE_VIEW"
            else:
                compared += 1
                if verdicts == {True}:
                    status = "MATCH"
                else:
                    status = "CONFLICT"
                    conflicts += 1
        out_fields.append({"field": field, "label": label,
                           "values": displays, "status": status})
    return {"sides": names, "fields": out_fields,
            "compared": compared, "conflicts": conflicts}
