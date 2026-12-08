"""构建稀疏倒排表和词项出现位置。"""

from collections import defaultdict

def invert(token_rows):
    intermediate = defaultdict(lambda: defaultdict(list))
    for key, tokens in token_rows.items():
        for position, token in enumerate(tokens):
            intermediate[token.term][key].append(position)
    return {term: {key: tuple(positions) for key, positions in entries.items()}
            for term, entries in intermediate.items()}
