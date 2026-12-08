"""换版盲试报告的结构化错误编码。

登记、结果或展示顺序中的每一处问题都收集为一条 ``ReportError``，
报告附带全部错误并判定本轮无可换版结论，而不是在首个错误处中断。
"""

from dataclasses import dataclass


# 登记侧冲突：同一实体出现互相矛盾的记录。
REGISTRATION_CONFLICT = 'registration_conflict'
# 登记中的试验区展示顺序配额无法满足（如班组数为奇数）。
QUOTA_INVALID = 'quota_invalid'
# 班组实际展示顺序与试验区配额不符。
ORDER_QUOTA_VIOLATION = 'order_quota_violation'
# 工单在新版或旧版缺少一侧结果。
MISSING_SIDE = 'missing_side_result'
# 指定深度内存在尚未审阅（或等级不可用）的通告。
UNREVIEWED_NOTICE = 'unreviewed_notice_within_depth'
# 同一通告在两版中的共同审阅等级不一致。
GRADE_CONFLICT = 'common_grade_conflict'
# 排名结构非法：通告编号重复或名次不连续。
MALFORMED_RANKING = 'malformed_ranking'
# 结果记录引用了登记名单之外的工单。
UNKNOWN_TICKET = 'unknown_ticket'
# 输入 JSON 结构与字段类型不符合约定。
MALFORMED_INPUT = 'malformed_input'


@dataclass(frozen=True)
class ReportError:
    """单条可定位的报告错误。

    ``area`` 为试验区编号，``crew`` 为班组编号，``ticket`` 为工单编号，
    不适用的定位字段为 ``None``。``reason`` 给出可直接复核的中文说明。
    """

    code: str
    reason: str
    area: str | None = None
    crew: str | None = None
    ticket: str | None = None

    def as_dict(self):
        return {key: value for key, value in (
            ('code', self.code), ('area', self.area), ('crew', self.crew),
            ('ticket', self.ticket), ('reason', self.reason)) if value is not None}
