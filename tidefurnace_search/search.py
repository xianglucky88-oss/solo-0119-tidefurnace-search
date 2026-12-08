"""协同约束、召回、融合、证据和结果深度。"""

from . import aliases as alias_tools
from .candidates import collect
from .char_recall import recall
from .coverage import ratio
from .field_scores import field_scores
from .fusion import fuse
from .phrase import contains_all
from .query import parse
from .rank_order import descending
from .results import make_hit

def search(index, text, *, model=None, role='crew', aliases=None, limit=8):
    if limit < 1:
        raise ValueError('结果深度须为正数')
    query = parse(text)
    if not query.terms:
        return ()
    terms = alias_tools.expand(query.terms, aliases or {})
    lexical, coverage = {}, {}
    for key in collect(index, terms, model, role):
        if contains_all(index, key, query.phrases):
            scores = field_scores(index, key, terms)
            coverage[key] = ratio(query.terms, (rows[key] for rows in index.rows.values()))
            lexical[key] = (2 * scores['title'] + scores['text']) * (0.7 + 0.3 * coverage[key])
    chars = {key: value for key, value in recall(index, text, model, role).items()
             if contains_all(index, key, query.phrases)}
    fused = fuse(descending(lexical), descending(chars))
    return tuple(make_hit(index, key, fused[key], coverage.get(key, 0.0), query)
                 for key in descending(fused)[:limit])
