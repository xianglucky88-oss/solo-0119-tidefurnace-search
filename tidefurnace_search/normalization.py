"""统一 Unicode 词形并保留原文字符偏移。"""

import unicodedata

def fold_with_offsets(text):
    pieces, offsets = [], []
    start = 0
    while start < len(text):
        end = start + 1
        while end < len(text) and unicodedata.category(text[end]).startswith('M'):
            end += 1
        folded = unicodedata.normalize('NFKC', text[start:end]).casefold()
        pieces.append(folded)
        offsets.extend([(start, end)] * len(folded))
        start = end
    return ''.join(pieces), offsets
