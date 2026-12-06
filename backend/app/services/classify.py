"""Deterministic keyword classifier for uploaded documents (no LLM involved)."""

RULES: list[tuple[str, tuple[str, ...]]] = [
    ("policy", ("policy schedule", "policy number", "terms and conditions", "exclusions", "sum insured")),
    ("claim_form", ("claim form", "claimant", "claim number", "claim no")),
    ("discharge_summary", ("discharge summary", "date of discharge", "date of admission")),
    ("invoice", ("invoice no", "invoice number", "bill no", "total amount", "invoice")),
    ("prescription", ("prescription", "rx:", "dosage advice")),
    ("id_proof", ("identity proof", "aadhaar", "passport", "driving licence", "voter id", "pan card")),
    ("soil_report", ("soil test", "soil health", "available nitrogen", "organic carbon")),
    ("court_filing", ("petitioner", "respondent", "plaintiff", "defendant", "hon'ble court", "case no")),
    ("agreement", ("agreement", "whereas", "witnesseth", "parties hereto")),
    ("notice", ("legal notice", "notice is hereby")),
    ("business_proof", ("certificate of incorporation", "partnership deed", "business registration", "gst certificate")),
    ("address_proof", ("address proof", "electricity bill", "rent agreement", "utility bill")),
    ("production_log", ("units_produced", "downtime_minutes")),
    ("site_notes", ("site report", "daily report", "site notes", "labour present")),
]


def classify_text(filename: str, text: str) -> str:
    hay = f"{filename} {text[:4000]}".lower()
    best, best_hits = "other", 0
    for doc_type, keys in RULES:
        hits = sum(1 for k in keys if k in hay)
        if hits > best_hits:
            best, best_hits = doc_type, hits
    return best
