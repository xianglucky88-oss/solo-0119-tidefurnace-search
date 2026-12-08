"""装配字段索引与语料长度统计。"""

from dataclasses import dataclass, field
from .tokens import tokenize
from .postings import invert
from .corpus_stats import average_lengths
from .eligibility import visible_keys
from .shingles import shingles

FIELDS = ('title', 'text')


@dataclass(frozen=True)
class Index:
    notices: dict
    rows: dict
    inverted: dict
    lengths: dict
    title_shingles: dict = field(default_factory=dict)
    _scope_cache: dict = field(default_factory=dict, compare=False, repr=False)


def build_index(notices):
    keyed = {}
    for notice in notices:
        if notice.key in keyed:
            raise ValueError(f'重复编号 {notice.key}')
        keyed[notice.key] = notice
    rows = {name: {key: tokenize(getattr(doc, name)) for key, doc in keyed.items()}
            for name in FIELDS}
    inverted = {name: invert(row) for name, row in rows.items()}
    titles = {key: shingles(doc.title) for key, doc in keyed.items()}
    return Index(keyed, rows, inverted, average_lengths(rows), titles)


def scoped_view(index, model, role):
    """返回只含该次查询可见通告的索引视图。

    视图复用主索引的词项元组、位置表与标题片段，不重新读取或切分任何
    通告正文；按 (机型, 角色) 缓存，首查与切换条件都只做轻量筛选与
    字典装配，IDF、长度归一及字符召回均落在查询当时的可见语料上。
    """
    keys = visible_keys(index.notices, model, role)
    if len(keys) == len(index.notices):
        return index
    cache_key = (model, role)
    cached = index._scope_cache.get(cache_key)
    if cached is not None:
        return cached
    allowed_set = set(keys)
    notices = {key: index.notices[key] for key in keys}
    rows = {name: {key: index.rows[name][key] for key in keys} for name in FIELDS}
    inverted = {
        name: {
            term: {key: positions for key, positions in postings.items() if key in allowed_set}
            for term, postings in index.inverted[name].items()
            if any(key in allowed_set for key in postings)
        }
        for name in FIELDS
    }
    title_shingles = {key: index.title_shingles[key] for key in keys}
    view = Index(notices, rows, inverted, average_lengths(rows), title_shingles)
    index._scope_cache[cache_key] = view
    return view
