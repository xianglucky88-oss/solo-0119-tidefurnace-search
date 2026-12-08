"""逐条运行查询判断并输出宏平均。"""

from statistics import mean
from .measures import measure
from .search import search

def evaluate(index, cases, *, aliases=None, depth=5):
    rows = []
    for text, model, role, grades in cases:
        hits = search(index, text, model=model, role=role, aliases=aliases, limit=depth)
        rows.append({'query': text, **measure((item.key for item in hits), grades, depth)})
    if not rows:
        raise ValueError('评估至少需要一个查询')
    summary = {key: mean(row[key] for row in rows) for key in ('ndcg', 'recall', 'mrr', 'judged')}
    return {'queries': rows, 'macro': summary}
