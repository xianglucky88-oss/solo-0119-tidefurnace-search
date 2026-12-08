"""按字段长度和频率计算经典 BM25 分数。"""

from .corpus_stats import idf

def score_term(frequency, count, corpus_count, length, average, k1=1.2, b=0.75):
    if not frequency:
        return 0.0
    denominator = frequency + k1 * (1 - b + b * length / (average or 1))
    return idf(corpus_count, count) * frequency * (k1 + 1) / denominator
