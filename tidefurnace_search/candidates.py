"""从字段倒排表取得候选并应用可访问条件。"""

from .eligibility import visible_keys


def collect(index, terms, model, role):
    allowed = set(visible_keys(index.notices, model, role))
    keys = set()
    for field in index.inverted.values():
        for term in terms:
            keys.update(field.get(term, ()))
    return keys & allowed
