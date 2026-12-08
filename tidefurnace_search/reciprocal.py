"""给首次相关通告的名次分配倒数分数。"""

def reciprocal_rank(keys, judgments, depth):
    for rank, key in enumerate(keys[:depth], start=1):
        if judgments.get(key, 0) > 0:
            return 1.0 / rank
    return 0.0
