"""基于唯一的排名和共同深度计算四类质量指标。"""

from .qrels import validate
from .ndcg import ndcg
from .recall_metric import recall_at
from .reciprocal import reciprocal_rank
from .judged_depth import judged_at

def measure(keys, judgments, depth=5):
    if depth < 1:
        raise ValueError('评估深度须为正数')
    keys = tuple(dict.fromkeys(keys))
    grades = validate(judgments)
    return {'ndcg': ndcg(keys, grades, depth), 'recall': recall_at(keys, grades, depth),
            'mrr': reciprocal_rank(keys, grades, depth), 'judged': judged_at(keys, grades, depth)}
