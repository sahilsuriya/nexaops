"""Transparent statistics for production logs: plain sums, ratios and a z-score baseline."""

import statistics
from collections import defaultdict
from pathlib import Path

from app.services.extraction import ExtractionError, read_csv_rows

REQUIRED = ["date", "line", "shift", "units_produced", "target_units"]
OPTIONAL = ["downtime_minutes", "downtime_reason", "defects", "defect_type"]
MAX_ROWS = 5000


def read_rows(path: Path, ext: str) -> tuple[list[str], list[dict]]:
    if ext == "csv":
        header, rows = read_csv_rows(path)
    elif ext == "xlsx":
        from openpyxl import load_workbook

        try:
            ws = load_workbook(str(path), read_only=True, data_only=True).worksheets[0]
            grid = [["" if c is None else str(c).strip() for c in r] for r in ws.iter_rows(values_only=True)]
        except Exception as exc:
            raise ExtractionError(f"Workbook could not be read: {type(exc).__name__}") from exc
        grid = [r for r in grid if any(r)]
        if len(grid) < 2:
            raise ExtractionError("Workbook has no data rows")
        header = [h.strip() for h in grid[0]]
        rows = [dict(zip(header, r, strict=False)) for r in grid[1:]]
    else:
        raise ExtractionError("Import supports CSV and XLSX only")
    header = [h.lower().replace(" ", "_") for h in header]
    rows = [{k.lower().replace(" ", "_"): v for k, v in r.items()} for r in rows[:MAX_ROWS]]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ExtractionError("Missing required column(s): " + ", ".join(missing))
    return header, rows


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def analyse(rows: list[dict]) -> dict:
    issues, clean = [], []
    for i, r in enumerate(rows, start=2):  # row 1 is the header
        units, target = _num(r.get("units_produced")), _num(r.get("target_units"))
        if units is None or target is None:
            issues.append({"row": i, "issue": "missing or non-numeric units_produced/target_units"})
            continue
        if units < 0 or target <= 0:
            issues.append({"row": i, "issue": "negative output or non-positive target"})
            continue
        dt = _num(r.get("downtime_minutes"))
        if r.get("downtime_minutes") not in (None, "") and dt is None:
            issues.append({"row": i, "issue": "non-numeric downtime_minutes"})
        if (dt or 0) > 0 and not r.get("downtime_reason"):
            issues.append({"row": i, "issue": "downtime recorded without a reason"})
        clean.append({**r, "_units": units, "_target": target, "_down": dt or 0.0, "_defects": _num(r.get("defects")) or 0.0, "_row": i})
    by_ls: dict[tuple, dict] = defaultdict(lambda: {"units": 0.0, "target": 0.0, "downtime": 0.0, "defects": 0.0})
    reasons: dict[str, float] = defaultdict(float)
    defects_by_line: dict[str, float] = defaultdict(float)
    defect_types: dict[str, float] = defaultdict(float)
    for r in clean:
        b = by_ls[(r.get("line", "?"), r.get("shift", "?"))]
        b["units"] += r["_units"]
        b["target"] += r["_target"]
        b["downtime"] += r["_down"]
        b["defects"] += r["_defects"]
        if r["_down"] > 0:
            reasons[(r.get("downtime_reason") or "unspecified").strip().lower()] += r["_down"]
        defects_by_line[r.get("line", "?")] += r["_defects"]
        if r["_defects"] > 0:
            defect_types[(r.get("defect_type") or "unspecified").strip().lower()] += r["_defects"]
    perf = [{"line": k[0], "shift": k[1], "units": v["units"], "target": v["target"], "attainment_pct": round(v["units"] / v["target"] * 100, 1) if v["target"] else None,
             "downtime_minutes": v["downtime"], "defects": v["defects"], "defect_rate_pct": round(v["defects"] / v["units"] * 100, 2) if v["units"] else None} for k, v in sorted(by_ls.items())]
    anomalies = []
    per_line: dict[str, list[dict]] = defaultdict(list)
    for r in clean:
        per_line[r.get("line", "?")].append(r)
    for line, rs in per_line.items():
        vals = [x["_units"] / x["_target"] for x in rs]
        if len(vals) >= 5 and (sd := statistics.pstdev(vals)) > 0:
            mean = statistics.fmean(vals)
            for x, v in zip(rs, vals, strict=True):
                z = (v - mean) / sd
                if abs(z) >= 2:
                    anomalies.append({"line": line, "date": x.get("date"), "shift": x.get("shift"), "attainment_pct": round(v * 100, 1), "z_score": round(z, 2),
                                      "baseline": f"mean {round(mean * 100, 1)}% over {len(vals)} rows, population std {round(sd * 100, 1)} pts; flagged when |z| >= 2"})
    top_reasons = sorted(reasons.items(), key=lambda kv: -kv[1])
    return {"rows_analysed": len(clean), "rows_total": len(rows), "performance": perf, "downtime_by_reason": [{"reason": k, "minutes": v} for k, v in top_reasons],
            "defects_by_line": [{"line": k, "defects": v} for k, v in sorted(defects_by_line.items())], "defect_types": [{"type": k, "count": v} for k, v in sorted(defect_types.items(), key=lambda kv: -kv[1])],
            "anomalies": anomalies[:20], "data_quality_issues": issues[:50], "data_quality_issue_count": len(issues),
            "method": "Sums and ratios of the uploaded rows; anomalies use a z-score on per-line attainment (needs >=5 rows)."}
