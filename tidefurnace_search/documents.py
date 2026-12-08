"""校验维修通告记录及权限维度。"""

from dataclasses import dataclass

@dataclass(frozen=True)
class Notice:
    key: str
    title: str
    text: str
    models: frozenset[str]
    access: str = 'crew'

    def __post_init__(self):
        if not self.key.strip() or not self.title.strip() or not self.models:
            raise ValueError('通告需要编号、标题及适用机型')
        if self.access not in {'crew', 'lead'}:
            raise ValueError('未知通告权限')
