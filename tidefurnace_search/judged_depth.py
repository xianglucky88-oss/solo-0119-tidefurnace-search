"""度量排名可被已评资料解释的比例。"""

def judged_at(keys, judgments, depth):
    shown = keys[:depth]
    return sum(key in judgments for key in shown) / len(shown) if shown else 0.0
