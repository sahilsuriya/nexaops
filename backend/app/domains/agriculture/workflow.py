import re

from pydantic import Field

from app.ai.providers.mock import mock_handler
from app.ai.retrieval.local import Citation
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.common import cite, draft_with_approval, load_ready_document

PARAMS = {
    "pH": r"p\.?h", "EC": r"e\.?c\b|electrical conductivity", "Organic carbon": r"organic carbon|o\.?c\b",
    "Nitrogen": r"(?:available )?nitrogen|\bn\b", "Phosphorus": r"(?:available )?phosph\w+|\bp\b|p2o5", "Potassium": r"(?:available )?potass\w+|\bk\b|k2o",
    "Sulphur": r"sulph\w+|sulfur|\bs\b", "Zinc": r"zinc|\bzn\b", "Iron": r"iron|\bfe\b", "Boron": r"boron|\bb\b", "Manganese": r"manganese|\bmn\b", "Copper": r"copper|\bcu\b",
}
_RATING = re.compile(r"\b(very low|low|medium|moderate|high|very high|normal|sufficient|deficient|optimum|adequate)\b", re.I)
_RANGE = re.compile(r"(?:range|normal|optimum|recommended)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)", re.I)


def extract_soil_values(text: str) -> list[dict]:
    """Line-based extraction: '<parameter> [: |] <number> <unit> [rating] [range a-b]'."""
    found = []
    for line in text.splitlines():
        for name, pat in PARAMS.items():
            m = re.match(rf"\s*(?:{pat})\s*(?:\([^)]*\))?\s*[:|\-=]?\s*(\d+(?:\.\d+)?)\s*([A-Za-z/%.]*(?:/[A-Za-z]+)?)", line, re.I)
            if m:
                rating, rng = _RATING.search(line), _RANGE.search(line)
                found.append({"parameter": name, "value": float(m.group(1)), "unit": m.group(2).strip(". ") or None, "rating_in_report": rating.group(1).lower() if rating else None,
                              "range_in_report": [float(rng.group(1)), float(rng.group(2))] if rng else None, "line": line.strip()[:200]})
                break
    return found


class SoilOut(WorkflowOutput):
    explanations: list[dict] = Field(default_factory=list)
    agronomist_questions: list[str] = Field(default_factory=list)


class SoilReport(AIWorkflow):
    workspace = "agriculture"
    name = "soil_report"
    prompt_key = "agriculture.soil_report"
    output_model = SoilOut

    def validate_input(self, payload: dict) -> dict:
        if not payload.get("document_id"):
            raise ValidationFailed("Choose an uploaded soil test report")
        return payload

    def gather_context(self, rc: RunContext) -> dict:
        doc, chunks = load_ready_document(rc.db, rc.tenant_id, rc.payload["document_id"])
        values, cites = [], []
        for ch in chunks:
            for v in extract_soil_values(ch.text):
                values.append({**v, "source_id": ch.source_id, "page": ch.page, "filename": doc.filename})
                cites.append(cite(doc, ch, v["line"]))
        rc.payload["_citations"] = cites
        return {"filename": doc.filename, "crop": rc.payload.get("crop"), "language": rc.payload.get("language", "en"), "values": values,
                "note": "Reference ranges appear only where the report itself states them."}

    def retrieve(self, rc, facts) -> list[Citation]:
        return rc.payload.get("_citations", [])[:30]

    def short_circuit(self, rc, facts, sources):
        if not facts["values"]:
            return {"summary": "I don't have enough evidence: no recognisable soil test values were found in this document.", "evidence_status": "insufficient",
                    "questions": ["Is this a soil test report? Try a clearer copy."], "explanations": [], "agronomist_questions": []}
        return None

    def finalize(self, rc, facts, out: SoilOut, sources) -> dict:
        content = {"values": facts["values"], "explanations": out.explanations, "agronomist_questions": out.agronomist_questions, "summary": out.summary}
        rec, appr = draft_with_approval(rc, kind="soil_report", title=f"Soil report explanation — {facts['filename']}", data=content, proposed=content,
                                        evidence=[{"type": "value", **{k: v[k] for k in ("parameter", "value", "unit", "rating_in_report", "page")}} for v in facts["values"]],
                                        rationale="Values were extracted from the uploaded report text. No fertiliser or pesticide doses are produced.",
                                        sources=[s.dict() for s in sources[:10]])
        return {"record_id": rec.id, "approval_id": appr.id, "values": facts["values"], "explanations": out.explanations,
                "agronomist_questions": out.agronomist_questions, "summary": out.summary, "questions": out.questions,
                "expert_confirmation_required": True}


@mock_handler("agriculture.soil_report")
def _mock(ctx: dict) -> dict:
    ex = []
    for v in ctx["values"]:
        unit = f" {v['unit']}" if v["unit"] else ""
        rating = f"The report rates it '{v['rating_in_report']}'." if v["rating_in_report"] else "The report gives no rating for this value."
        rng = f" Report-stated range: {v['range_in_report'][0]}–{v['range_in_report'][1]}." if v["range_in_report"] else " No reference range was stated in the report."
        ex.append({"parameter": v["parameter"], "meaning": f"Measured {v['value']}{unit}. {rating}{rng}"})
    return {"summary": f"Extracted {len(ctx['values'])} soil values from {ctx['filename']}. Interpretation needs local agronomist confirmation.",
            "evidence_status": "partial", "questions": [], "cited_source_ids": list(dict.fromkeys(v["source_id"] for v in ctx["values"])),
            "explanations": ex, "agronomist_questions": [f"Given these values and the {ctx.get('crop') or 'intended'} crop, which nutrients need attention locally?",
                                                          "Which reference ranges does your region use for these parameters?", "Is a repeat sample advisable before any inputs are planned?"]}
