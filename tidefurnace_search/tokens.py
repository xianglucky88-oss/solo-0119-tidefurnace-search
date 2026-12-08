"""将设备编号、拉丁词和单个汉字变为有位置的词项。"""

from dataclasses import dataclass
import re
from .normalization import fold_with_offsets

HAN = r'[\u3400-\u9fff]'
LETTER_OR_DIGIT = rf'(?!{HAN})[^\W_]'
WORD = re.compile(rf'{HAN}|(?:{LETTER_OR_DIGIT})+(?:[-_](?:{LETTER_OR_DIGIT})+)*')

@dataclass(frozen=True)
class Token:
    term: str
    start: int
    end: int

def tokenize(text):
    folded, offsets = fold_with_offsets(text)
    return tuple(Token(match[0], offsets[match.start()][0], offsets[match.end() - 1][1])
                 for match in WORD.finditer(folded))
