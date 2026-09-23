"""Evidence linking: exact extraction provenance first, keyword search only as fallback."""
import re


def attach_extraction_evidence(findings, rich_fields):
    """Attach the exact OCR line/box that produced each field value.

    Rule findings carry detected values shaped like "name=value; name=value",
    so field names parse out directly and map to the extraction record's own
    evidence (match-offset based, never guessed). Findings with no parseable
    field link are left untouched for the keyword fallback.
    """
    rich_fields = rich_fields or {}
    for f in findings:
        ev = []
        for part in re.split(r";\s*", f.get("detected_value", "") or ""):
            m = re.match(r"([\w]+)=(.*)$", part.strip())
            if not m:
                continue
            rec = rich_fields.get(m.group(1))
            if isinstance(rec, dict) and rec.get("evidence"):
                ev.append({**rec["evidence"], "field": m.group(1)})
        if ev:
            # de-duplicate identical boxes
            seen, uniq = set(), []
            for e in ev:
                key = (e.get("side"), e.get("text"),
                       json_key(e.get("box")))
                if key not in seen:
                    seen.add(key)
                    uniq.append(e)
            f["evidence"] = uniq
    return findings


def json_key(box):
    try:
        return tuple(tuple(round(float(c), 1) for c in p) for p in (box or []))
    except Exception:
        return None


def link_evidence(findings, ocr_lines):
    """Fallback only: crude keyword search for findings that still have no
    machine evidence. Never invents boxes; findings keep [] when unmatched."""
    for f in findings:
        if f.get("evidence"):
            continue
        key = (f.get("detected_value", "") + " " + f.get("name", "")).lower()
        toks = [t for t in key.replace("=", " ").replace(",", " ").split() if len(t) > 2][:8]
        hits = []
        for ln in ocr_lines:
            lt = (ln.get("text", "") or "").lower()
            if any(t in lt for t in toks):
                hits.append(ln)
            if len(hits) >= 3:
                break
        f["evidence"] = hits
    return findings
