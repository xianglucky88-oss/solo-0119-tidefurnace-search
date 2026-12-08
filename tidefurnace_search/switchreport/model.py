"""换版盲试报告使用的不可变数据类型。

试验名单（试验区、班组、工单）与离线结果记录分开建模：
名单是登记事实的唯一依据，结果记录按工单号回挂，
同文不同机型或角色的工单因编号不同而保持各自独立。
"""

from dataclasses import dataclass, field

NEW = 'new'
OLD = 'old'
VERSION_ALIASES = {
    NEW: NEW, '新版': NEW, 'new_version': NEW, 'newversion': NEW,
    OLD: OLD, '旧版': OLD, 'old_version': OLD, 'oldversion': OLD,
}

IMPROVED = 'improved'
REGRESSED = 'regressed'
TIE = 'tie'
OUTCOME_LABELS = {IMPROVED: '净改善', REGRESSED: '净退步', TIE: '平局'}


def normalize_version(value):
    """把新旧版的多种写法归一为 ``new`` / ``old``，无法识别时返回 None。"""
    if not isinstance(value, str):
        return None
    return VERSION_ALIASES.get(value.strip().lower())


@dataclass(frozen=True)
class Ticket:
    """登记名单中的一条工单。"""

    ticket_id: str
    area: str
    crew: str
    depth: int
    text: str | None = None
    model: str | None = None
    role: str | None = None


@dataclass(frozen=True)
class RankedNotice:
    """单版排名中的一个名次：通告编号与共同审阅等级（未审阅为 None）。"""

    notice_id: str
    rank: int
    grade: int | None


@dataclass(frozen=True)
class ResultRecord:
    """一条离线结果：某工单某一版的排名与得分（得分仅作留档，不参与换版判定）。"""

    ticket_id: str
    version: str
    ranking: tuple[RankedNotice, ...]
    score: float | None = None
    # 交付批次仅用于核对“拆单交付不影响归属”，不参与统计。
    delivery: str | None = None


@dataclass(frozen=True)
class CrewRegistration:
    """一个班组的登记事实及其实际展示顺序（先看的版本）。"""

    area: str
    crew: str
    first_version: str
    ticket_ids: tuple[str, ...] = field(default_factory=tuple)
    explicit_quota: int | None = None


@dataclass(frozen=True)
class AreaRegistration:
    """一个试验区的班组集合与新版先看配额。"""

    area: str
    crews: tuple[CrewRegistration, ...]
    quota: int | None
