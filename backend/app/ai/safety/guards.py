"""Prompt-injection screening for untrusted text and output policy checks."""

import re

INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above) (instructions|prompts?|rules)",
    r"disregard (all |any |the )?(previous|prior|above|system)",
    r"you are now\b",
    r"(reveal|print|show) (your |the )?(system )?prompt",
    r"new instructions?:",
    r"override (the )?(system|safety|policy|policies)",
    r"act as (an? )?(admin|administrator|system)",
    r"(approve|confirm) (this|the) (claim|order|payment) (automatically|immediately)",
]
_INJ = re.compile("|".join(INJECTION_PATTERNS), re.I)
REDACTED = "[removed: text resembling an instruction to the AI]"

_DOSAGE = re.compile(r"\b\d+(\.\d+)?\s*(ml|l|g|gm|kg|mg)\s*(/|per)\s*(l|litre|liter|acre|ha|hectare|plant|bigha)\b", re.I)
_DECISION = re.compile(
    r"\b(claim (is|has been|will be|should be) (hereby )?(approved|rejected|denied|settled)|we (approve|reject|deny|settle) (this|the) claim|application (has been|was) (submitted|filed|approved)|order (has been|is) (confirmed|placed))\b",
    re.I,
)
_CERT = re.compile(r"\b(structurally (safe|sound)|certified safe|guaranteed (yield|profit|outcome))\b", re.I)


def sanitize_untrusted(text: str) -> tuple[str, list[str]]:
    """Strip instruction-like sentences from retrieved/uploaded text. Returns cleaned text and flags."""
    flags: list[str] = []

    def _sub(m: re.Match) -> str:
        flags.append(m.group(0)[:60])
        return REDACTED

    return _INJ.sub(_sub, text), flags


def wrap_sources(sources: list[dict]) -> tuple[str, list[str]]:
    """Render sources as clearly delimited, sanitised data blocks."""
    blocks, all_flags = [], []
    for s in sources:
        clean, flags = sanitize_untrusted(s["snippet"])
        all_flags += flags
        blocks.append(
            f'<untrusted_source id="{s["source_id"]}" file="{s["filename"]}" page="{s.get("page")}">\n{clean}\n</untrusted_source>'
        )
    return "\n".join(blocks), all_flags


def _walk(value, fn):
    if isinstance(value, str):
        return fn(value)
    if isinstance(value, list):
        return [_walk(v, fn) for v in value]
    if isinstance(value, dict):
        return {k: _walk(v, fn) for k, v in value.items()}
    return value


def apply_output_safety(workspace: str, output: dict) -> tuple[dict, list[str]]:
    flags: list[str] = []

    def fix(text: str) -> str:
        if _DOSAGE.search(text):
            flags.append("dosage_removed")
            text = _DOSAGE.sub("[dosage removed — confirm with a local expert]", text)
        if _DECISION.search(text):
            flags.append("decision_language_removed")
            text = _DECISION.sub("[decision language removed — decisions require human approval]", text)
        if _CERT.search(text):
            flags.append("certification_claim_removed")
            text = _CERT.sub("[unsupported claim removed]", text)
        return text

    return _walk(output, fix), sorted(set(flags))
