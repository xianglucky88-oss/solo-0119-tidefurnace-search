"""从字段倒排表取得候选并应用可访问条件。"""

from .eligibility import allowed

def collect(index, terms, model, role):
    if role not in {'crew', 'lead'}:
        raise ValueError('未知查询角色')
    keys = set()
    for field in index.inverted.values():
        for term in terms:
            keys.update(field.get(term, ()))
    return {key for key in keys if allowed(index.notices[key], model, role)}
