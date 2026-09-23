"""Centralized overall-verdict calculation.

Single authoritative function used by every endpoint that can change an
inspection's verdict (analyze, field update, visual verification, listing
compare, physical check). Priority: FAIL > REVIEW > PASS.

- Rule findings, listing conflicts and physical outcome are combined here —
  nowhere else. Endpoints must NOT compute the final verdict on their own.
- A later re-evaluation recomputes from PERSISTED stage states (stored rule
  findings, stored listing conflicts, stored physical record), so it can
  never silently erase a FAIL/REVIEW produced by another inspection stage.
"""

VALID = ("PASS", "REVIEW", "FAIL")
_RANK = {"PASS": 0, "REVIEW": 1, "FAIL": 2}


def _norm(v):
    v = str(v or "").strip().upper()
    return v if v in _RANK else "REVIEW"


def calculate_overall_verdict(rule_verdict="REVIEW", listing_conflicts=None,
                              physical_status=None):
    """Combine stage outcomes into one authoritative verdict.

    rule_verdict: PASS/FAIL/REVIEW from the rule engine findings.
    listing_conflicts: persisted non-empty list -> at least REVIEW
      (conflicts are officer-review items, never auto-FAIL).
    physical_status: "FAIL" -> FAIL; "REVIEW" -> at least REVIEW.

    Returns {"verdict", "reasons", "stages"} where stages names each
    contributing stage verdict for auditability.
    """
    stages = {"rules": _norm(rule_verdict)}
    if listing_conflicts:
        stages["listing"] = "REVIEW"
    phys = _norm(physical_status) if physical_status else None
    if phys in ("REVIEW", "FAIL"):
        stages["physical"] = phys
    final = max(stages.values(), key=lambda v: _RANK[v])
    reasons = []
    if stages.get("listing") == "REVIEW":
        reasons.append("listing conflict needs officer review")
    if stages.get("physical") == "FAIL":
        reasons.append("physical quantity check failed")
    elif stages.get("physical") == "REVIEW":
        reasons.append("physical quantity check needs officer review")
    if final == "FAIL" and stages.get("rules") == "FAIL":
        reasons.append("rule violation confirmed by available evidence")
    return {"verdict": final, "reasons": reasons, "stages": stages}


def rule_verdict_from_statuses(statuses):
    """Derive the rules-stage verdict from stored finding statuses."""
    normed = [_norm(s) for s in (statuses or [])] or ["REVIEW"]
    return max(normed, key=lambda v: _RANK[v])
