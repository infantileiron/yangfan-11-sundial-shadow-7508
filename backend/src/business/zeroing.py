"""测角仪轮换接零。

测角仪轮换上台时，相邻两台仪器在同测点上各留读数。同测角差按最短有符号差
合成两台仪器的零位差，再沿最短轮换链把各仪器的零位接到基准仪（G0）。断网
补传的冲突同测记录全部保留：每一批补传是一套独立的取值，与首轮读数各构成
一种零位对法。轮换绕回原仪器时，链式零位与同测直测零位的闭合差必须落在校
准容差内。接不到基准仪的读数搁置。
"""
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from .angles import mean_direction, signed_delta

REFERENCE = "G0"
MAX_EDGE_OPTIONS = 8
MAX_INSTRUMENT_OPTIONS = 16


@dataclass
class Zeroing:
    offsets: dict = field(default_factory=dict)      # 测角仪 -> [首选零位, *其余对法]
    ties_used: dict = field(default_factory=dict)    # 测角仪 -> 接零用到的同测记录
    closure: float = 0.0                             # 轮换闭合差（°）
    conflicts: int = 0                               # 保留的冲突同测读数（条）


def build_zeroing(calibration, holdout, closure_tolerance):
    points = [*calibration, *holdout]
    if not any(point.instrument == REFERENCE for point in points):
        raise ValueError(f"缺少基准仪 {REFERENCE} 的读数，无法接零。")

    readings = defaultdict(lambda: defaultdict(list))  # 同测点 -> 测角仪 -> [(刻度角, 补传批次)]
    for point in points:
        if point.tie_id:
            bucket = readings[point.tie_id][point.instrument]
            if all(point.azimuth != known for known, _ in bucket):
                bucket.append((point.azimuth, point.batch))
    conflicts = sum(
        len(bucket) - 1
        for by_instrument in readings.values() for bucket in by_instrument.values()
    )

    edges = defaultdict(dict)  # (小编号, 大编号) -> 同测点 -> 测角仪 -> [(刻度角, 批次)]
    for tie_id, by_instrument in readings.items():
        for pair in combinations(sorted(by_instrument), 2):
            edges[pair][tie_id] = by_instrument

    edge_options = {}
    for pair, ties in edges.items():
        low, high = pair
        primary_deltas = {}
        versions = defaultdict(dict)  # 批次 -> 同测点 -> 按该批读数算的零位差
        for tie_id in sorted(ties):
            pair_readings = ties[tie_id]
            first_low, first_high = pair_readings[low][0][0], pair_readings[high][0][0]
            primary_deltas[tie_id] = signed_delta(first_low, first_high)
            batches = defaultdict(lambda: ([], []))
            for azimuth, batch in pair_readings[low][1:]:
                batches[batch][0].append(azimuth)
            for azimuth, batch in pair_readings[high][1:]:
                batches[batch][1].append(azimuth)
            for batch, (low_values, high_values) in batches.items():
                low_value = low_values[0] if low_values else first_low
                high_value = high_values[0] if high_values else first_high
                versions[batch][tie_id] = signed_delta(low_value, high_value)
        options = [mean_direction(primary_deltas.values())]
        for batch in sorted(versions, key=str):
            deltas = [versions[batch].get(tie_id, delta) for tie_id, delta in primary_deltas.items()]
            options.append(mean_direction(deltas))
        deduped = []
        for option in options:
            if not any(abs(signed_delta(option, known)) < 1e-9 for known in deduped):
                deduped.append(option)
            if len(deduped) > MAX_EDGE_OPTIONS:
                raise ValueError(
                    f"测角仪 {low}↔{high} 的同测记录冲突过多，零位对法超过 {MAX_EDGE_OPTIONS} 种，请先人工核对。"
                )
        edge_options[pair] = deduped

    adjacency = defaultdict(list)
    for low, high in edge_options:
        adjacency[low].append(high)
        adjacency[high].append(low)
    for neighbors in adjacency.values():
        neighbors.sort()

    zeroing = Zeroing(conflicts=conflicts)
    zeroing.offsets[REFERENCE] = [0.0]
    zeroing.ties_used[REFERENCE] = []
    tree_edges = set()
    queue = [REFERENCE]
    for current in queue:  # 广度优先，沿最短轮换链接零
        for neighbor in adjacency[current]:
            if neighbor in zeroing.offsets:
                continue
            pair = (min(current, neighbor), max(current, neighbor))
            combined = []
            for head in zeroing.offsets[current]:
                for option in edge_options[pair]:
                    value = head + option if current == pair[0] else head - option
                    value = signed_delta(0, value)
                    if not any(abs(signed_delta(value, known)) < 1e-9 for known in combined):
                        combined.append(value)
                    if len(combined) > MAX_INSTRUMENT_OPTIONS:
                        raise ValueError(
                            f"测角仪 {neighbor} 的零位对法超过 {MAX_INSTRUMENT_OPTIONS} 种，请先人工核对冲突的同测记录。"
                        )
            zeroing.offsets[neighbor] = combined
            labels = [f"{tie_id}({pair[0]}↔{pair[1]})" for tie_id in sorted(edges[pair])]
            zeroing.ties_used[neighbor] = [*zeroing.ties_used[current], *labels]
            tree_edges.add(pair)
            queue.append(neighbor)

    residuals = []
    for pair, options in edge_options.items():
        if pair in tree_edges:
            continue
        low, high = pair
        residual = signed_delta(zeroing.offsets[low][0] + options[0], zeroing.offsets[high][0])
        residuals.append(abs(residual))
        if abs(residual) > closure_tolerance:
            sample_ties = "、".join(sorted(edges[pair]))
            raise ValueError(
                f"测角仪轮换闭合差 {abs(residual):.2f}° 超出校准容差 {closure_tolerance}°"
                f"（{low}↔{high} 同测点 {sample_ties}），请复测零位后重传。"
            )
    zeroing.closure = max(residuals, default=0.0)
    return zeroing
