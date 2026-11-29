from collections import defaultdict
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class ShadowPoint:
    sample_id: str
    minute: int
    azimuth: float
    pitch: float
    reference: float | None
    instrument: str
    tie_id: str | None
    batch: str | None


def shifted(point, zero):
    """把某台测角仪的刻度角换算到基准仪零位。"""
    return replace(point, azimuth=(point.azimuth - zero) % 360)


def split_observations(rows):
    groups = defaultdict(list)
    backfilled = set()
    deduplicated = 0
    for row in rows:
        minute = row["minute"]
        azimuth = row["azimuth_deg"] % 360
        reference = row["reference_deg"]
        split = row["split"]
        instrument = row["instrument"]
        tie_id = row["tie_id"] or None
        batch = row["batch"] or None
        if int(minute) != minute:
            raise ValueError(f"{row['sample_id']} 的模拟分钟须为整数。")
        if (reference is None) != (split == "待放样"):
            raise ValueError("标定与留出点必须提供参考角，待放样点必须留空。")
        if batch is not None:
            # 断网补传按批去重：同批重试、读数完全一致的记录不重复计入标定；
            # 读数不一致的冲突记录全部保留，交由零位对法处理。
            key = (batch, instrument, tie_id, split, int(minute), azimuth, row["pitch_deg"], reference)
            if key in backfilled:
                deduplicated += 1
                continue
            backfilled.add(key)
        groups[split].append(ShadowPoint(
            row["sample_id"], int(minute), azimuth, row["pitch_deg"], reference, instrument, tie_id, batch,
        ))
    calibration, holdout, candidates = (groups[name] for name in ("标定", "留出", "待放样"))
    if not candidates:
        raise ValueError("至少需要 1 个待放样点。")
    return calibration, holdout, candidates, deduplicated


def require_coverage(calibration, holdout):
    if len(calibration) < 36 or len(holdout) < 12:
        raise ValueError("接到基准仪后，至少还需 36 个可用标定点与 12 个可用留出点。")
    for name, group in (("标定", calibration), ("留出", holdout)):
        if len({point.minute // 360 for point in group}) != 4:
            raise ValueError(f"{name}测次须覆盖全部四个模拟时段（每段 6 小时）。")
        if len({int(point.azimuth // 90) for point in group}) != 4:
            raise ValueError(f"{name}测次须覆盖全部四个方位象限。")
