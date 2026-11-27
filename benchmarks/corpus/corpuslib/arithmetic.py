"""算术工具函数。"""

from __future__ import annotations


def safe_divide(a: float, b: float) -> float:
    """返回 a/b；除数为 0 时抛 ValueError。"""
    if b == 0:
        raise ValueError("divisor is zero")
    return a / b


def clamp(value: float, lo: float, hi: float) -> float:
    """把 value 限制在闭区间 [lo, hi] 内。"""
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def average(numbers: list[float]) -> float:
    """返回列表平均值；空列表返回 0.0。"""
    if not numbers:
        return 0.0
    return sum(numbers) / len(numbers)
