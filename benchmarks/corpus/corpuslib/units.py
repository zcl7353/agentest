"""单位换算与温度判断函数。"""

from __future__ import annotations


def celsius_to_fahrenheit(celsius: float) -> float:
    """摄氏度转华氏度：F = C * 9 / 5 + 32。"""
    return celsius * 9 / 5 + 32


def fahrenheit_to_celsius(fahrenheit: float) -> float:
    """华氏度转摄氏度：C = (F - 32) * 5 / 9。"""
    return (fahrenheit - 32) * 5 / 9


def km_to_miles(km: float) -> float:
    """公里转英里：1 km = 0.621371 mi。"""
    return km * 0.621371


def miles_to_km(miles: float) -> float:
    """英里转公里：1 mi = 1.609344 km。"""
    return miles * 1.609344


def is_freezing(celsius: float) -> bool:
    """摄氏温度小于等于 0 时返回 True。"""
    return celsius <= 0


def classify_temperature(celsius: float) -> str:
    """按摄氏温度分类：小于 0 为 "cold"，0 到 30（含）为 "mild"，大于 30 为 "hot"。"""
    if celsius < 0:
        return "cold"
    if celsius <= 30:
        return "mild"
    return "hot"
