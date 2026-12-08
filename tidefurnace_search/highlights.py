"""计算短语优先的原文字段匹配范围并合并交叠。"""

from .phrase import locate

def spans(tokens, terms, phrases):
    matched = [(t.start, t.end) for t in tokens if t.term in terms]
    matched.extend(span for phrase in phrases for span in locate(phrase, tokens))
    merged = []
    for start, end in sorted(set(matched)):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return tuple(merged)
