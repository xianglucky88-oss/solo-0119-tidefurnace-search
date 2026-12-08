"""计算显式衰减的等级相关性收益。"""

from math import log2

def discounted(grades):
    return sum((2 ** grade - 1) / log2(rank + 1) for rank, grade in enumerate(grades, start=1))
