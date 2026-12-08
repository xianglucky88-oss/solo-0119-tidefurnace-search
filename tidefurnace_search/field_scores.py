"""分别累计标题与正文的 BM25 贡献。"""

from .bm25 import score_term

def field_scores(index, key, terms):
    result = {}
    for field, postings in index.inverted.items():
        score = 0.0
        for term, weight in terms.items():
            hits = postings.get(term, {})
            score += weight * score_term(len(hits.get(key, ())), len(hits), len(index.notices),
                                         len(index.rows[field][key]), index.lengths[field])
        result[field] = score
    return result
