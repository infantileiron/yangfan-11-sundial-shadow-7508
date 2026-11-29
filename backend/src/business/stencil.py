from itertools import combinations

from .angles import clock_label, display_azimuth, features, signed_delta
from .observations import shifted


def candidate_row(point, model, zeroing, parameter, drawing_tolerance):
    row = {
        "sample_id": point.sample_id,
        "clock": clock_label(point.minute),
        "instrument": point.instrument,
        "original_deg": display_azimuth(point.azimuth),
        "zero_shift_deg": None,
        "corrected_deg": None,
        "correction_deg": None,
        "spread_deg": None,
        "solution_sets": None,
        "crosses_north": None,
        "decision": "暂缓放样",
        "ties": "",
        "note": "",
    }
    options = zeroing.offsets.get(point.instrument)
    if options is None:
        row["note"] = f"测角仪 {point.instrument} 未接到基准仪，读数先搁置。"
        return row
    aligned = [shifted(point, zero) for zero in options]
    corrections = [float(value) for value in model.predict([features(item, periodic=True) for item in aligned])]
    corrected = [item.azimuth + correction for item, correction in zip(aligned, corrections)]
    primary, primary_corrected = corrections[0], corrected[0]
    spread = max((abs(signed_delta(a, b)) for a, b in combinations(corrected, 2)), default=0.0)
    any_recheck = any(abs(correction) >= parameter for correction in corrections)
    row.update({
        "zero_shift_deg": round(options[0], 3),
        "corrected_deg": display_azimuth(primary_corrected),
        "correction_deg": round(primary, 3),
        "spread_deg": round(spread, 3),
        "solution_sets": len(options),
        "crosses_north": bool(not 0 <= primary_corrected < 360),
        "ties": ";".join(zeroing.ties_used[point.instrument]),
    })
    if len(options) > 1 and (any_recheck or spread > drawing_tolerance):
        reasons = []
        if any_recheck:
            reasons.append("有零位对法判返校")
        if spread > drawing_tolerance:
            reasons.append(f"各套影线方位差 {spread:.2f}° 超出画线公差 {drawing_tolerance}°")
        row["note"] = "；".join(reasons) + "，暂缓放样。"
    elif abs(primary) >= parameter:
        row["decision"] = "转台返校"
    else:
        row["decision"] = "按角放样"
    return row


def workshop_stencil(rows):
    stencil = sorted(rows, key=lambda row: (row["clock"], row["sample_id"]))
    layout = [row for row in stencil if row["decision"] == "按角放样"]
    ties_used = sorted({tie for row in layout for tie in row["ties"].split(";") if tie})
    return {
        "layout": layout,
        "recheck": [row for row in stencil if row["decision"] == "转台返校"],
        "held": [row for row in stencil if row["decision"] == "暂缓放样"],
        "north_crossings": [row["sample_id"] for row in stencil if row["crosses_north"]],
        "ties_used": ties_used,
        "angle_unit": "degree_clockwise_from_north",
    }
