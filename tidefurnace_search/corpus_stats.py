"""提供倒排排名的长度归一化与逆文档频率。"""

from math import log1p

def average_lengths(rows):
    return {field: sum(map(len, entries.values())) / max(1, len(entries))
            for field, entries in rows.items()}

def idf(size, frequency):
    if not 0 <= frequency <= size:
        raise ValueError('文档频次越界')
    return log1p((size - frequency + 0.5) / (frequency + 0.5))
