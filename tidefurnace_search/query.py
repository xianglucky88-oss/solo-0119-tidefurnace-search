"""解析带引号短语和普通设备查询。"""

from dataclasses import dataclass
import re
from .tokens import tokenize

@dataclass(frozen=True)
class Query:
    terms: tuple[str, ...]
    phrases: tuple[tuple[str, ...], ...]

def parse(text):
    if text.count('"') % 2:
        raise ValueError('查询引号不匹配')
    phrases = tuple(tuple(t.term for t in tokenize(match[1]))
                    for match in re.finditer(r'"([^"]*)"', text))
    if any(not phrase for phrase in phrases):
        raise ValueError('短语为空')
    return Query(tuple(dict.fromkeys(t.term for t in tokenize(text))), phrases)
