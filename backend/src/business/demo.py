from math import cos, sin, tau
from random import Random

ZERO = {"G0": 0.0, "G1": 1.2, "G2": -0.8}  # 各测角仪相对基准仪 G0 的零位（演示真值）
INSTRUMENTS = ("G0", "G1", "G2")


def demo_rows():
    rng = Random(52111)
    rows = []

    def delta(minute, azimuth, pitch):
        return (
            -1.6 + 2.9 * cos(tau * minute / 1440) + 1.1 * sin(tau * minute / 1440)
            + 1.5 * sin(tau * azimuth / 360) + 0.25 * pitch
        )

    def add(sample_id, split, minute, instrument, true_azimuth, pitch, tie_id=None, batch=None):
        reading = (true_azimuth + ZERO.get(instrument, 0.0) + rng.gauss(0, 0.02)) % 360
        reference = None
        if split != "待放样":
            reference = (true_azimuth + delta(minute, true_azimuth, pitch) + rng.gauss(0, 0.09)) % 360
        row = {
            "sample_id": sample_id, "split": split, "minute": minute,
            "azimuth_deg": round(reading, 3), "pitch_deg": pitch,
            "reference_deg": None if reference is None else round(reference, 3),
            "instrument": instrument, "tie_id": tie_id, "batch": batch,
        }
        rows.append(row)
        return row

    for split, prefix, points in (("标定", "C", 96), ("留出", "H", 48)):
        for index in range(points):
            minute = (index * 1440 // points + rng.randrange(1440 // points)) % 1440
            azimuth = round(rng.randrange(36000) / 100, 2)
            pitch = rng.choice([-4, -2, 0, 2, 4])
            add(f"YC-{prefix}{index + 1:03}", split, minute, INSTRUMENTS[index % 3], azimuth, pitch)

    # 轮换同测点：G0→G1→G2→绕回 G0，每次交接 4 个同测点
    handovers = (
        ("G0", "G1", (25, 140, 230, 320), (100, 400, 800, 1200)),
        ("G1", "G2", (60, 170, 255, 345), (200, 500, 900, 1300)),
        ("G2", "G0", (10, 110, 200, 290), (300, 600, 1000, 1380)),
    )
    tie_no = 0
    for first, second, azimuths, minutes in handovers:
        for true_azimuth, minute in zip(azimuths, minutes):
            tie_no += 1
            tie_id = f"T{tie_no:02}"
            pitch = rng.choice([-2, 0, 2])
            add(f"YC-{tie_id}-{first}", "标定", minute, first, true_azimuth, pitch, tie_id=tie_id)
            add(f"YC-{tie_id}-{second}", "标定", minute, second, true_azimuth, pitch, tie_id=tie_id)

    # B-1124：断网补传的标定读数；同批重试原样重传，标定时去重
    backfilled = []
    for index in range(4):
        minute = 240 + index * 240
        azimuth = round(rng.randrange(36000) / 100, 2)
        pitch = rng.choice([-2, 0, 2])
        backfilled.append(add(f"YC-B4{index + 1:02}", "标定", minute, "G1", azimuth, pitch, batch="B-1124"))
    for index, row in enumerate(backfilled):
        rows.append({**row, "sample_id": f"YC-R4{index + 1:02}"})

    # B-1125：绕回基准仪的同测记录补传，G2 读数与首轮不一致（冲突，各份都保留）
    for tie_no in range(9, 13):
        original = next(row for row in rows if row["sample_id"] == f"YC-T{tie_no:02}-G2")
        rows.append({
            **original, "sample_id": f"YC-T{tie_no:02}-G2B",
            "azimuth_deg": round((original["azimuth_deg"] + 0.7) % 360, 3), "batch": "B-1125",
        })

    # B-1126：T02 的 G1 补传读数略有出入（小冲突，不足以暂缓放样）
    original = next(row for row in rows if row["sample_id"] == "YC-T02-G1")
    rows.append({
        **original, "sample_id": "YC-T02-G1B",
        "azimuth_deg": round((original["azimuth_deg"] + 0.1) % 360, 3), "batch": "B-1126",
    })

    # G9 未参与轮换同测，读数接不到基准仪，先搁置
    for index in range(3):
        add(f"YC-G9{index + 1:02}", "标定", 120 + index * 480, "G9", 45 + index * 90, 0)

    pending = [
        ("YC-P01", "G0", 1439, 359.8, 0),
        ("YC-P02", "G1", 1, 359.8, 0),
        ("YC-P03", "G0", 720, 180.0, -4),
        ("YC-P04", "G2", 360, 85.0, 2),
        ("YC-P05", "G9", 1110, 268.0, -1),
        ("YC-P06", "G1", 180, 10.0, 0),
    ]
    for sample_id, instrument, minute, azimuth, pitch in pending:
        add(sample_id, "待放样", minute, instrument, azimuth, pitch)
    return rows
