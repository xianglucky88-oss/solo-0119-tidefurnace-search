"""装配字段索引与语料长度统计。"""

from dataclasses import dataclass
from .tokens import tokenize
from .postings import invert
from .corpus_stats import average_lengths

@dataclass(frozen=True)
class Index:
    notices: dict
    rows: dict
    inverted: dict
    lengths: dict

def build_index(notices):
    keyed = {}
    for notice in notices:
        if notice.key in keyed:
            raise ValueError(f'重复编号 {notice.key}')
        keyed[notice.key] = notice
    rows = {field: {key: tokenize(getattr(doc, field)) for key, doc in keyed.items()}
            for field in ('title', 'text')}
    return Index(keyed, rows, {field: invert(row) for field, row in rows.items()}, average_lengths(rows))
