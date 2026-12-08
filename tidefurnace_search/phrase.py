"""从字段位置表验证词序连续的短语。"""

def locate(phrase, tokens):
    if not phrase:
        return ()
    terms = tuple(token.term for token in tokens)
    return tuple((tokens[pos].start, tokens[pos + len(phrase) - 1].end)
                 for pos in range(len(terms) - len(phrase) + 1)
                 if terms[pos:pos + len(phrase)] == phrase)

def contains_all(index, key, phrases):
    return all(any(locate(phrase, rows[key]) for rows in index.rows.values())
               for phrase in phrases)
