"""按标题字符片段重叠程度生成近似候选。"""

from .eligibility import allowed
from .shingles import shingles

def jaccard(left, right):
    return len(left & right) / max(1, len(left | right))

def recall(index, text, model, role, threshold=0.12):
    target = shingles(text)
    result = {}
    for key, notice in index.notices.items():
        if allowed(notice, model, role):
            similarity = jaccard(target, shingles(notice.title))
            if similarity >= threshold:
                result[key] = similarity
    return result
