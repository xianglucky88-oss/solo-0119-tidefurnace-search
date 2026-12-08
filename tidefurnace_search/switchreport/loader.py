"""解析换版盲试的登记与结果输入。

加载器只做结构与字段类型校验，输出不可变数据对象；
重复登记、配额冲突、等级冲突等语义问题由报告引擎统一裁决，
保证打乱交付顺序或重发相同记录不会改变解析结果。
"""

from dataclasses import dataclass

from .errors import MALFORMED_INPUT, ReportError
from .model import (
    AreaRegistration,
    CrewRegistration,
    RankedNotice,
    ResultRecord,
    Ticket,
    normalize_version,
)


@dataclass(frozen=True)
class LoadedInput:
    round_id: str | None
    min_net_improvement: int
    two_sided_threshold: float
    default_depth: int | None
    areas: tuple[AreaRegistration, ...]
    tickets: tuple[Ticket, ...]
    records: tuple[ResultRecord, ...]
    errors: tuple[ReportError, ...]


def _is_int(value):
    return type(value) is int


def _parse_ranking(raw, ticket_id, version, errors):
    if not isinstance(raw, list):
        errors.append(ReportError(
            MALFORMED_INPUT, f'工单 {ticket_id} {version} 版排名须是通告列表',
            ticket=ticket_id))
        return ()
    ranking = []
    for position, entry in enumerate(raw, start=1):
        if not isinstance(entry, dict):
            errors.append(ReportError(
                MALFORMED_INPUT, f'工单 {ticket_id} {version} 版第 {position} 项不是对象',
                ticket=ticket_id))
            continue
        notice_id = entry.get('notice_id')
        if not isinstance(notice_id, str) or not notice_id:
            errors.append(ReportError(
                MALFORMED_INPUT,
                f'工单 {ticket_id} {version} 版第 {position} 项缺少通告编号',
                ticket=ticket_id))
            continue
        rank = entry.get('rank', position)
        if not _is_int(rank) or rank < 1:
            errors.append(ReportError(
                MALFORMED_INPUT,
                f'工单 {ticket_id} {version} 版通告 {notice_id} 名次非法',
                ticket=ticket_id))
            rank = position
        grade = entry.get('grade')
        if grade is not None and (not _is_int(grade) or grade < 0):
            errors.append(ReportError(
                MALFORMED_INPUT,
                f'工单 {ticket_id} {version} 版通告 {notice_id} 审阅等级非法',
                ticket=ticket_id))
            grade = None
        score = entry.get('score')
        ranking.append(RankedNotice(notice_id, rank, grade))
    return tuple(ranking)


def _parse_thresholds(payload, errors):
    thresholds = payload.get('thresholds', {})
    if not isinstance(thresholds, dict):
        thresholds = {}
        errors.append(ReportError(MALFORMED_INPUT, 'thresholds 须是对象'))
    min_gain = thresholds.get('min_net_improvement', 1)
    if not _is_int(min_gain) or min_gain <= 0:
        errors.append(ReportError(
            MALFORMED_INPUT, '试验约定的净改善正数下限 min_net_improvement 须是正整数'))
        min_gain = 1
    p_limit = thresholds.get('two_sided_p', 0.05)
    if not isinstance(p_limit, (int, float)) or isinstance(p_limit, bool) or not 0 < p_limit <= 1:
        errors.append(ReportError(
            MALFORMED_INPUT, '双侧概率阈值 two_sided_p 须是 (0, 1] 内的数'))
        p_limit = 0.05
    return min_gain, float(p_limit)


def parse_input(payload):
    """把纯数据（通常来自 JSON）解析为 :class:`LoadedInput`。"""
    errors = []
    if not isinstance(payload, dict):
        errors.append(ReportError(MALFORMED_INPUT, '输入顶层须是对象'))
        return LoadedInput(None, 1, 0.05, None, (), (), (), tuple(errors))

    round_id = payload.get('round_id')
    if round_id is not None and not isinstance(round_id, str):
        errors.append(ReportError(MALFORMED_INPUT, 'round_id 须是字符串'))
        round_id = None

    default_depth = payload.get('default_depth')
    if default_depth is not None and (not _is_int(default_depth) or default_depth < 1):
        errors.append(ReportError(MALFORMED_INPUT, 'default_depth 须是正整数'))
        default_depth = None

    min_gain, p_limit = _parse_thresholds(payload, errors)

    tickets = []
    areas = []
    raw_areas = payload.get('areas', [])
    if not isinstance(raw_areas, list):
        errors.append(ReportError(MALFORMED_INPUT, 'areas 须是列表'))
        raw_areas = []
    for raw_area in raw_areas:
        if not isinstance(raw_area, dict):
            errors.append(ReportError(MALFORMED_INPUT, '试验区条目须是对象'))
            continue
        area = raw_area.get('area_id')
        if not isinstance(area, str) or not area:
            errors.append(ReportError(MALFORMED_INPUT, '试验区缺少 area_id'))
            continue
        quota = raw_area.get('new_first_quota')
        if quota is not None and (not _is_int(quota) or quota < 0):
            errors.append(ReportError(
                MALFORMED_INPUT, f'试验区 {area} 的新版先看配额非法', area=area))
            quota = None
        raw_crews = raw_area.get('crews', [])
        if not isinstance(raw_crews, list):
            errors.append(ReportError(
                MALFORMED_INPUT, f'试验区 {area} 的 crews 须是列表', area=area))
            raw_crews = []
        crews = []
        for raw_crew in raw_crews:
            if not isinstance(raw_crew, dict):
                errors.append(ReportError(
                    MALFORMED_INPUT, f'试验区 {area} 的班组条目须是对象', area=area))
                continue
            crew = raw_crew.get('crew_id')
            if not isinstance(crew, str) or not crew:
                errors.append(ReportError(
                    MALFORMED_INPUT, f'试验区 {area} 存在缺少 crew_id 的班组', area=area))
                continue
            first = normalize_version(raw_crew.get('first_version'))
            if first is None:
                errors.append(ReportError(
                    MALFORMED_INPUT,
                    f'班组 {area}/{crew} 的 first_version 须是新版或旧版',
                    area=area, crew=crew))
                first = 'new'
            crew_ticket_ids = []
            raw_tickets = raw_crew.get('tickets', [])
            if not isinstance(raw_tickets, list):
                errors.append(ReportError(
                    MALFORMED_INPUT, f'班组 {area}/{crew} 的 tickets 须是列表',
                    area=area, crew=crew))
                raw_tickets = []
            for raw_ticket in raw_tickets:
                if not isinstance(raw_ticket, dict):
                    errors.append(ReportError(
                        MALFORMED_INPUT, f'班组 {area}/{crew} 存在非对象工单',
                        area=area, crew=crew))
                    continue
                ticket_id = raw_ticket.get('ticket_id')
                if not isinstance(ticket_id, str) or not ticket_id:
                    errors.append(ReportError(
                        MALFORMED_INPUT,
                        f'班组 {area}/{crew} 存在缺少 ticket_id 的工单',
                        area=area, crew=crew))
                    continue
                depth = raw_ticket.get('depth', default_depth)
                if not _is_int(depth) or depth < 1:
                    errors.append(ReportError(
                        MALFORMED_INPUT,
                        f'工单 {ticket_id} 缺少合法的指定深度 depth',
                        area=area, crew=crew, ticket=ticket_id))
                    depth = 1
                tickets.append(Ticket(
                    ticket_id, area, crew, depth,
                    raw_ticket.get('text'), raw_ticket.get('model'),
                    raw_ticket.get('role')))
                crew_ticket_ids.append(ticket_id)
            crews.append(CrewRegistration(
                area, crew, first, tuple(crew_ticket_ids), quota))
        areas.append(AreaRegistration(area, tuple(crews), quota))

    records = []
    raw_records = payload.get('results', [])
    if not isinstance(raw_records, list):
        errors.append(ReportError(MALFORMED_INPUT, 'results 须是列表'))
        raw_records = []
    for raw_record in raw_records:
        if not isinstance(raw_record, dict):
            errors.append(ReportError(MALFORMED_INPUT, '结果条目须是对象'))
            continue
        ticket_id = raw_record.get('ticket_id')
        if not isinstance(ticket_id, str) or not ticket_id:
            errors.append(ReportError(MALFORMED_INPUT, '结果记录缺少 ticket_id'))
            continue
        version = normalize_version(raw_record.get('version'))
        if version is None:
            errors.append(ReportError(
                MALFORMED_INPUT,
                f'工单 {ticket_id} 的结果记录缺少合法 version',
                ticket=ticket_id))
            continue
        ranking = _parse_ranking(
            raw_record.get('ranking', []), ticket_id, version, errors)
        score = raw_record.get('score')
        if score is not None and (
                not isinstance(score, (int, float)) or isinstance(score, bool)):
            errors.append(ReportError(
                MALFORMED_INPUT, f'工单 {ticket_id} {version} 版得分非法',
                ticket=ticket_id))
            score = None
        delivery = raw_record.get('delivery')
        if delivery is not None and not isinstance(delivery, str):
            delivery = None
        records.append(ResultRecord(
            ticket_id, version, ranking,
            None if score is None else float(score), delivery))

    return LoadedInput(
        round_id, min_gain, p_limit, default_depth,
        tuple(areas), tuple(tickets), tuple(records), tuple(errors))
