from math import atan2, cos, degrees, hypot, radians, sin, tau


def cycle(value, period):
    radians_ = tau * value / period
    return sin(radians_), cos(radians_)


def signed_delta(origin, destination):
    return (destination - origin + 180) % 360 - 180


def mean_direction(angles):
    """合成若干最短角差（度），结果归一到 [-180,180)。跨正北时按圆周均值取短角。"""
    angles = list(angles)
    y = sum(sin(radians(angle)) for angle in angles)
    x = sum(cos(radians(angle)) for angle in angles)
    if hypot(y, x) < 1e-9 * max(1, len(angles)):
        raise ValueError("同测记录互相矛盾，零位角差无法合成，请先人工核对。")
    return degrees(atan2(y, x))


def features(point, periodic):
    if periodic:
        return (*cycle(point.minute, 1440), *cycle(point.azimuth, 360), point.pitch)
    return point.minute, point.azimuth, point.pitch


def display_azimuth(angle):
    return round(angle % 360, 3) % 360


def clock_label(minute):
    hours, minutes = divmod(minute, 60)
    return f"{hours:02d}:{minutes:02d}"
