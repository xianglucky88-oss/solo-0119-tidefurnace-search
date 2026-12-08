"""测量正相关通告进入指定深度的比例。"""

def recall_at(keys, judgments, depth):
    positive = {key for key, grade in judgments.items() if grade > 0}
    return len(set(keys[:depth]) & positive) / len(positive) if positive else 0.0
