"""围绕可定位证据截取正文并转换相对偏移。"""

from dataclasses import dataclass

@dataclass(frozen=True)
class Snippet:
    text: str
    offset: int
    highlights: tuple

def excerpt(text, ranges, width=88):
    if width <= 0:
        raise ValueError('摘要宽度须为正数')
    if not ranges:
        return Snippet(text[:width], 0, ())
    start = max(0, ranges[0][0] - width // 4)
    end = min(len(text), max(start + width, ranges[0][1]))
    clipped = tuple((a - start, b - start) for a, b in ranges if start <= a < b <= end)
    return Snippet(text[start:end], start, clipped)
