"""按理想等级序列归一化排序收益。"""

from .gain import discounted

def ndcg(keys, judgments, depth):
    ideal = discounted(sorted(judgments.values(), reverse=True)[:depth])
    actual = discounted([judgments.get(key, 0) for key in keys[:depth]])
    return actual / ideal if ideal else 0.0
