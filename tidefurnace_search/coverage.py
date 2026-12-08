"""计算原查询词在多字段中的覆盖率。"""

def ratio(terms, rows):
    original = set(terms)
    if not original:
        return 0.0
    seen = {token.term for row in rows for token in row}
    return len(seen & original) / len(original)
