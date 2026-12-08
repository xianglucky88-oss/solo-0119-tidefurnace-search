"""以分数和稳定通告标识对候选排序。"""

def descending(scores):
    return tuple(sorted(scores, key=lambda key: (-scores[key], key)))

def ranks(order):
    return {key: rank for rank, key in enumerate(order, start=1)}
