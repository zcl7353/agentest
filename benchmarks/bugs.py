"""种子 bug 语料：每个 bug 是某个正确函数的一个已知缺陷变体。

detection 评估用这个文件构造 buggy 项目，再检查生成的测试
能否在正确项目上通过、在 buggy 项目上失败。
"""

from agentest.eval.corpus import BugSpec

BUGS = [
    BugSpec(
        id="arithmetic.safe_divide",
        module="arithmetic",
        function="safe_divide",
        category="缺少边界检查",
        description="除数为 0 时没有抛 ValueError，直接执行除法导致 ZeroDivisionError",
        buggy_source="""def safe_divide(a: float, b: float) -> float:
    \"\"\"返回 a/b；除数为 0 时抛 ValueError。\"\"\"
    return a / b
""",
    ),
    BugSpec(
        id="arithmetic.clamp",
        module="arithmetic",
        function="clamp",
        category="边界返回值写反",
        description="低于下界时返回 hi、高于上界时返回 lo，两端都写反",
        buggy_source="""def clamp(value: float, lo: float, hi: float) -> float:
    \"\"\"把 value 限制在闭区间 [lo, hi] 内。\"\"\"
    if value < lo:
        return hi
    if value > hi:
        return lo
    return value
""",
    ),
    BugSpec(
        id="search.find_max",
        module="search",
        function="find_max",
        category="初始值错误",
        description="用 0 作为最大值初值，全负数列表时错误返回 0",
        buggy_source="""def find_max(numbers: list[int]) -> int | None:
    \"\"\"返回最大值；空列表返回 None。\"\"\"
    if not numbers:
        return None
    best = 0
    for n in numbers:
        if n > best:
            best = n
    return best
""",
    ),
    BugSpec(
        id="search.binary_search",
        module="search",
        function="binary_search",
        category="越界错误",
        description="上界初始化为 len(arr) 而非 len(arr)-1，目标不存在时可能 IndexError",
        buggy_source="""def binary_search(arr: list[int], target: int) -> int:
    \"\"\"在升序数组中二分查找，返回下标；找不到返回 -1。\"\"\"
    lo, hi = 0, len(arr)
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
""",
    ),
    BugSpec(
        id="search.count_occurrences",
        module="search",
        function="count_occurrences",
        category="越界错误",
        description="循环范围少了一个元素，漏统计最后一个元素",
        buggy_source="""def count_occurrences(items: list[int], target: int) -> int:
    \"\"\"统计 target 在列表中的出现次数。\"\"\"
    count = 0
    for i in range(len(items) - 1):
        if items[i] == target:
            count += 1
    return count
""",
    ),
    BugSpec(
        id="search.is_sorted",
        module="search",
        function="is_sorted",
        category="条件取反",
        description="比较方向写反，降序列表被误判为有序",
        buggy_source="""def is_sorted(items: list[int]) -> bool:
    \"\"\"判断列表是否非降序排列；空列表和单元素返回 True。\"\"\"
    for i in range(len(items) - 1):
        if items[i] < items[i + 1]:
            return False
    return True
""",
    ),
    BugSpec(
        id="units.celsius_to_fahrenheit",
        module="units",
        function="celsius_to_fahrenheit",
        category="缺少偏移",
        description="忘记加 32，0°C 会返回 0 而不是 32°F",
        buggy_source="""def celsius_to_fahrenheit(celsius: float) -> float:
    \"\"\"摄氏度转华氏度：F = C * 9 / 5 + 32。\"\"\"
    return celsius * 9 / 5
""",
    ),
    BugSpec(
        id="units.fahrenheit_to_celsius",
        module="units",
        function="fahrenheit_to_celsius",
        category="公式错误",
        description="把 5/9 写成 4/9，212°F 会被算成 80°C 而不是 100°C",
        buggy_source="""def fahrenheit_to_celsius(fahrenheit: float) -> float:
    \"\"\"华氏度转摄氏度：C = (F - 32) * 5 / 9。\"\"\"
    return (fahrenheit - 32) * 4 / 9
""",
    ),
    BugSpec(
        id="units.km_to_miles",
        module="units",
        function="km_to_miles",
        category="系数错误",
        description="用了反向系数 1.609344，1 公里被算成 1.609 英里而不是 0.621 英里",
        buggy_source="""def km_to_miles(km: float) -> float:
    \"\"\"公里转英里：1 km = 0.621371 mi。\"\"\"
    return km * 1.609344
""",
    ),
    BugSpec(
        id="units.classify_temperature",
        module="units",
        function="classify_temperature",
        category="边界错误",
        description="用 <= 0 代替 < 0，0°C 被分成 cold，按约定应为 mild",
        buggy_source="""def classify_temperature(celsius: float) -> str:
    \"\"\"按摄氏温度分类：小于 0 为 \"cold\"，0 到 30（含）为 \"mild\"，大于 30 为 \"hot\"。\"\"\"
    if celsius <= 0:
        return "cold"
    if celsius <= 30:
        return "mild"
    return "hot"
""",
    ),
    BugSpec(
        id="units.is_freezing",
        module="units",
        function="is_freezing",
        category="边界错误",
        description="用 < 代替 <=，0°C 被判定为不结冰",
        buggy_source="""def is_freezing(celsius: float) -> bool:
    \"\"\"摄氏温度小于等于 0 时返回 True。\"\"\"
    return celsius < 0
""",
    ),
]
