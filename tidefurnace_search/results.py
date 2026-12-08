"""装配可访问的检索结果与证据信息。"""

from dataclasses import dataclass
from .excerpt import Snippet, excerpt
from .highlights import spans

@dataclass(frozen=True)
class Hit:
    key: str
    title: str
    score: float
    coverage: float
    excerpt: Snippet

def make_hit(index, key, score, coverage, query):
    notice = index.notices[key]
    marks = spans(index.rows['text'][key], query.terms, query.phrases)
    return Hit(key, notice.title, score, coverage, excerpt(notice.text, marks))
