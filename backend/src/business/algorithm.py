from .observations import require_coverage, shifted, split_observations
from .calibration import fit
from .profile import PROFILE
from .stencil import candidate_row
from .zeroing import REFERENCE, build_zeroing


def analyze(rows, parameter):
    tolerances = PROFILE["tolerances"]
    drawing_tolerance = tolerances["drawing_deg"]["value"]
    closure_tolerance = tolerances["closure_deg"]["value"]
    calibration, holdout, candidates, deduplicated = split_observations(rows)
    zeroing = build_zeroing(calibration, holdout, closure_tolerance)
    usable_calibration = [
        shifted(point, zeroing.offsets[point.instrument][0])
        for point in calibration if point.instrument in zeroing.offsets
    ]
    usable_holdout = [
        shifted(point, zeroing.offsets[point.instrument][0])
        for point in holdout if point.instrument in zeroing.offsets
    ]
    require_coverage(usable_calibration, usable_holdout)
    _, baseline_error = fit(usable_calibration, usable_holdout, periodic=False)
    model, periodic_error = fit(usable_calibration, usable_holdout, periodic=True)
    output = [candidate_row(point, model, zeroing, parameter, drawing_tolerance) for point in candidates]
    output.sort(key=lambda row: (row["correction_deg"] is None, -abs(row["correction_deg"] or 0), row["sample_id"]))
    rechecks = sum(row["decision"] == "转台返校" for row in output)
    held = sum(row["decision"] == "暂缓放样" for row in output)
    deferred = sum(
        1 for point in (*calibration, *holdout, *candidates) if point.instrument not in zeroing.offsets
    )
    notes = [
        "模拟时钟对应馆内投影灯顺序，整圈标定使用人工光源。",
        "同一夹具的角度校订可复用。更换灯臂或基座后需重新标定。",
        f"各测角仪零位经同测点链接到基准仪 {REFERENCE}，跨正北按最短角差计算。",
    ]
    if zeroing.conflicts:
        notes.append(f"断网补传的 {zeroing.conflicts} 条冲突同测记录已全部保留，并按零位对法逐套核验。")
    if deferred:
        notes.append(f"{deferred} 条读数所在的测角仪未接到基准仪，已先行搁置。")
    return {
        "summary": f"{len(output)} 条待放样影线，{rechecks} 条返校，{held} 条暂缓。",
        "rows": output,
        "metrics": [
            {"label": "原始分钟与方位角留出 MAE（°）", "value": round(baseline_error, 4)},
            {"label": "周期特征留出 MAE（°）", "value": round(periodic_error, 4)},
            {"label": "跨正北待放样点", "value": sum(1 for row in output if row["crosses_north"])},
            {"label": "轮换闭合差（°）", "value": round(zeroing.closure, 4)},
            {"label": "补传去重（条）", "value": deduplicated},
            {"label": "搁置读数（条）", "value": deferred},
        ],
        "notes": notes,
    }
