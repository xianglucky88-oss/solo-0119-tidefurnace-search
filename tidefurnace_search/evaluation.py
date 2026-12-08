"""逐条运行查询判断并输出宏平均。"""

from statistics import mean
from .index import scoped_view
from .measures import measure
from .search import search


def evaluate(index, cases, *, aliases=None, depth=5):
    rows = []
    for text, model, role, grades in cases:
        scope = scoped_view(index, model, role)
        hits = search(index, text, model=model, role=role, aliases=aliases, limit=depth)
        # 评估语料与检索语料一致：判断集中不可见的通告不进入任何指标，
        # 召回分母只包含本身份可见且判定相关的通告，结果仍按给定深度评估。
        visible = set(scope.notices)
        scoped_grades = {key: grade for key, grade in grades.items() if key in visible}
        rows.append({'query': text,
                     **measure((item.key for item in hits), scoped_grades, depth)})
    if not rows:
        raise ValueError('评估至少需要一个查询')
    summary = {key: mean(row[key] for row in rows) for key in ('ndcg', 'recall', 'mrr', 'judged')}
    return {'queries': rows, 'macro': summary}
