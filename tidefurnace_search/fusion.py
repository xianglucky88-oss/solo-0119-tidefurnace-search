"""融合两套召回名次并处理各自缺席的候选。"""

from .rank_order import ranks

def fuse(lexical, character, offset=30):
    if offset < 1:
        raise ValueError('融合平滑参数须为正数')
    lists = ((ranks(lexical), 1.0), (ranks(character), 0.65))
    return {key: sum(weight / (offset + positions[key]) for positions, weight in lists if key in positions)
            for key in set(lexical) | set(character)}
