"""为查询追加有折扣的替代词并保留原词权重。"""

def expand(terms, aliases, discount=0.55):
    if not 0 <= discount <= 1:
        raise ValueError('替代词折扣必须位于 0 到 1')
    weighted = dict.fromkeys(terms, 1.0)
    for term in terms:
        for alternative in aliases.get(term, ()):
            weighted.setdefault(alternative, discount)
    return weighted
