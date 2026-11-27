"""查找与判断工具函数。"""

from __future__ import annotations


def find_max(numbers: list[int]) -> int | None:
    """返回最大值；空列表返回 None。"""
    if not numbers:
        return None
    best = numbers[0]
    for n in numbers[1:]:
        if n > best:
            best = n
    return best


def binary_search(arr: list[int], target: int) -> int:
    """在升序数组中二分查找，返回下标；找不到返回 -1。"""
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1


def count_occurrences(items: list[int], target: int) -> int:
    """统计 target 在列表中的出现次数。"""
    count = 0
    for item in items:
        if item == target:
            count += 1
    return count


def is_sorted(items: list[int]) -> bool:
    """判断列表是否非降序排列；空列表和单元素返回 True。"""
    for i in range(len(items) - 1):
        if items[i] > items[i + 1]:
            return False
    return True
