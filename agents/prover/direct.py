"""Полностью заданные пределы одночлена в целой точке."""
import re


def power_limit(query):
    text = query.strip().strip("$").strip()
    match = re.fullmatch(
        r"(?:[Вв]ычисли\s+)?\\lim_\{\s*x\s*(?:\\to|→)\s*(-?\d{1,2})\s*\}\s*x\^(?:\{([1-9]\d?)\}|([1-9]))", text)
    if not match:
        return None
    point, power = int(match[1]), int(match[2] or match[3])
    return (point, power) if abs(point**power) <= 10**9 else None
