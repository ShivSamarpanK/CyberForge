"""Link findings to OCR bounding boxes by keyword search."""
def link_evidence(findings, ocr_lines):
    for f in findings:
        key = (f.get("detected_value","") + " " + f.get("name","")).lower()
        toks = [t for t in key.replace("=", " ").replace(",", " ").split() if len(t) > 2][:8]
        hits = []
        for ln in ocr_lines:
            lt = ln.get("text","").lower()
            if any(t in lt for t in toks):
                hits.append(ln)
            if len(hits) >= 3: break
        f["evidence"] = hits
    return findings
