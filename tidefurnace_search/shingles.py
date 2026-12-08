"""构造标题字符三元组供近似检索。"""

def shingles(text, size=3):
    if size < 1:
        raise ValueError('片段长度须为正数')
    compact = ''.join(char for char in text.casefold() if char.isalnum())
    if len(compact) < size:
        return frozenset([compact]) if compact else frozenset()
    return frozenset(compact[offset:offset+size] for offset in range(len(compact)-size+1))
