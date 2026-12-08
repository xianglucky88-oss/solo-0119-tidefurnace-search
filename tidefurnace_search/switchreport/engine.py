"""换版盲试报告引擎：校验登记、逐工单判定并完成精确随机化推断。

统计设计
--------
每个班组以登记的展示顺序（新版先看或旧版先看）观察同一批工单的两版结果。
在“换版无效、仅展示位置有影响”的原假设下，交换一个班组的展示顺序只会
交换该班组工单“先看/后看”两个位置上的观察；令

    d_b = (先看位置的版本命中数 - 后看位置的版本命中数) 对班组 b 求和

则每个合法分配给出的轮次净改善 S 为各班组 ±d_b 之和。对照范围是满足各
试验区“新版先看”配额的全部等可能分配，双侧概率为 |S| 不小于实测值的
分配占比，包括绝对值恰好相等的分配。
"""

from collections import OrderedDict
from dataclasses import dataclass

from .errors import (
    GRADE_CONFLICT,
    MALFORMED_RANKING,
    MISSING_SIDE,
    ORDER_QUOTA_VIOLATION,
    QUOTA_INVALID,
    REGISTRATION_CONFLICT,
    UNKNOWN_TICKET,
    UNREVIEWED_NOTICE,
    ReportError,
)
from .model import IMPROVED, NEW, OLD, REGRESSED, TIE
from .randomization import LegalAllocation, exact_randomization

GRADE_FLOOR = 2


@dataclass(frozen=True)
class TicketOutcome:
    ticket_id: str
    area: str
    crew: str
    depth: int
    new_hit: bool
    old_hit: bool
    # 先看位置看到的版本及其是否命中，后看位置同理。
    first_version: str
    first_hit: bool
    second_version: str
    second_hit: bool
    outcome: str
    delta: int
    # 每个班组的展示顺序贡献 d：先看命中减后看命中，在班组内对工单求和。
    position_delta: int


def _check_ranking(ticket_id, version, ranking, depth, errors):
    """校验单版排名结构与指定深度内的审阅完整性，返回是否可继续。"""
    seen = set()
    expected_rank = 1
    for entry in ranking:
        if entry.notice_id in seen:
            errors.append(ReportError(
                MALFORMED_RANKING,
                f'工单 {ticket_id} {version} 版排名中通告 {entry.notice_id} 重复',
                ticket=ticket_id))
        seen.add(entry.notice_id)
        if entry.rank != expected_rank:
            errors.append(ReportError(
                MALFORMED_RANKING,
                f'工单 {ticket_id} {version} 版名次不连续：'
                f'第 {expected_rank} 位登记为 {entry.rank}',
                ticket=ticket_id))
        expected_rank += 1
    if len(ranking) < depth:
        errors.append(ReportError(
            MALFORMED_RANKING,
            f'工单 {ticket_id} {version} 版排名长度 {len(ranking)} 小于指定深度 {depth}',
            ticket=ticket_id))
        return False
    for entry in ranking[:depth]:
        if entry.grade is None:
            errors.append(ReportError(
                UNREVIEWED_NOTICE,
                f'工单 {ticket_id} {version} 版指定深度内通告 '
                f'{entry.notice_id} 尚未审阅',
                ticket=ticket_id))
    return not any(
        e.ticket == ticket_id and e.code == UNREVIEWED_NOTICE for e in errors)


def _check_common_grades(ticket_id, new_ranking, old_ranking, depth, errors):
    new_grades = {e.notice_id: e.grade for e in new_ranking[:depth]}
    old_grades = {e.notice_id: e.grade for e in old_ranking[:depth]}
    for notice_id in sorted(set(new_grades) & set(old_grades)):
        if new_grades[notice_id] != old_grades[notice_id]:
            errors.append(ReportError(
                GRADE_CONFLICT,
                f'工单 {ticket_id} 的通告 {notice_id} 在两版中的共同审阅等级'
                f'不一致：新版 {new_grades[notice_id]}，旧版 {old_grades[notice_id]}',
                ticket=ticket_id))


def _hit_within_depth(ranking, depth):
    return any(entry.grade is not None and entry.grade >= GRADE_FLOOR
               for entry in ranking[:depth])


def build_report(loaded):
    """根据 :class:`~tidefurnace_search.switchreport.loader.LoadedInput` 生成报告字典。"""
    errors = list(loaded.errors)

    # --- 1. 登记去重与冲突裁决（名单、班组归属、深度均以登记为准）---
    tickets_by_id = OrderedDict()
    crew_map = OrderedDict()
    area_order = []
    for area in loaded.areas:
        area_order.append(area.area)
        for crew in area.crews:
            key = (area.area, crew.crew)
            if key in crew_map:
                errors.append(ReportError(
                    REGISTRATION_CONFLICT,
                    f'班组 {area.area}/{crew.crew} 在登记中重复出现且归属冲突',
                    area=area.area, crew=crew.crew))
                continue
            crew_map[key] = crew

    for ticket in loaded.tickets:
        key = (ticket.area, ticket.crew)
        if key not in crew_map:
            errors.append(ReportError(
                REGISTRATION_CONFLICT,
                f'工单 {ticket.ticket_id} 归属的班组 {key[0]}/{key[1]} 未登记',
                area=ticket.area, crew=ticket.crew, ticket=ticket.ticket_id))
            continue
        previous = tickets_by_id.get(ticket.ticket_id)
        if previous is not None:
            same_registration = (
                previous.area == ticket.area and previous.crew == ticket.crew
                and previous.depth == ticket.depth
                and previous.model == ticket.model and previous.role == ticket.role
                and previous.text == ticket.text)
            if not same_registration:
                errors.append(ReportError(
                    REGISTRATION_CONFLICT,
                    f'工单 {ticket.ticket_id} 在登记中出现互相矛盾的归属或深度',
                    area=ticket.area, crew=ticket.crew, ticket=ticket.ticket_id))
            # 完全相同的重发记录：静默去重，不产生错误。
            continue
        tickets_by_id[ticket.ticket_id] = ticket

    # --- 2. 试验区配额合法性与实际展示顺序核对 ---
    quota_by_area = {}
    for area in loaded.areas:
        crew_count = len(area.crews)
        quota = area.quota
        if quota is None:
            if crew_count % 2:
                errors.append(ReportError(
                    QUOTA_INVALID,
                    f'试验区 {area.area} 班组数 {crew_count} 为奇数，'
                    '无法均分为新版先看与旧版先看，且未显式登记配额',
                    area=area.area))
                quota_by_area[area.area] = None
                continue
            quota = crew_count // 2
        if not 0 <= quota <= crew_count:
            errors.append(ReportError(
                QUOTA_INVALID,
                f'试验区 {area.area} 配额 {quota} 超出班组数 {crew_count}',
                area=area.area))
            quota_by_area[area.area] = None
            continue
        quota_by_area[area.area] = quota
        actual_new_first = sum(
            1 for crew in area.crews if crew.first_version == NEW)
        if actual_new_first != quota:
            errors.append(ReportError(
                ORDER_QUOTA_VIOLATION,
                f'试验区 {area.area} 实际新版先看班组 {actual_new_first} 个，'
                f'与登记配额 {quota} 不符',
                area=area.area))

    # --- 3. 结果记录去重并按工单回挂（交付批次与顺序不影响归属）---
    results = {}
    for record in loaded.records:
        ticket = tickets_by_id.get(record.ticket_id)
        if ticket is None:
            errors.append(ReportError(
                UNKNOWN_TICKET,
                f'结果记录引用的工单 {record.ticket_id} 不在试验名单内，已排除',
                ticket=record.ticket_id))
            continue
        key = (record.ticket_id, record.version)
        previous = results.get(key)
        if previous is not None:
            if previous.ranking != record.ranking or previous.score != record.score:
                errors.append(ReportError(
                    REGISTRATION_CONFLICT,
                    f'工单 {record.ticket_id} {record.version} 版存在互相矛盾的'
                    '重发结果记录', ticket=record.ticket_id))
            # 完全相同的重发记录：静默去重。
            continue
        results[key] = record

    # --- 4. 逐工单核对两版排名、共同等级与深度内命中 ---
    outcomes = []
    for ticket_id, ticket in tickets_by_id.items():
        new_record = results.get((ticket_id, NEW))
        old_record = results.get((ticket_id, OLD))
        if new_record is None or old_record is None:
            missing = NEW if new_record is None else OLD
            errors.append(ReportError(
                MISSING_SIDE,
                f'工单 {ticket_id} 缺少{ "新" if missing == NEW else "旧"}版结果',
                area=ticket.area, crew=ticket.crew, ticket=ticket_id))
            continue
        new_ok = _check_ranking(
            ticket_id, '新', new_record.ranking, ticket.depth, errors)
        old_ok = _check_ranking(
            ticket_id, '旧', old_record.ranking, ticket.depth, errors)
        if not new_ok or not old_ok:
            continue
        _check_common_grades(
            ticket_id, new_record.ranking, old_record.ranking,
            ticket.depth, errors)
        # 等级冲突属于致命问题，该工单不进入净改善统计。
        if any(e.ticket == ticket_id and e.code == GRADE_CONFLICT for e in errors):
            continue
        new_hit = _hit_within_depth(new_record.ranking, ticket.depth)
        old_hit = _hit_within_depth(old_record.ranking, ticket.depth)
        if new_hit and not old_hit:
            outcome, delta = IMPROVED, 1
        elif old_hit and not new_hit:
            outcome, delta = REGRESSED, -1
        else:
            outcome, delta = TIE, 0
        crew = crew_map[(ticket.area, ticket.crew)]
        first_version = crew.first_version
        if first_version == NEW:
            first_hit, second_hit, second_version = new_hit, old_hit, OLD
        else:
            first_hit, second_hit, second_version = old_hit, new_hit, NEW
        outcomes.append(TicketOutcome(
            ticket_id, ticket.area, ticket.crew, ticket.depth,
            new_hit, old_hit, first_version, first_hit,
            second_version, second_hit, outcome, delta,
            int(first_hit) - int(second_hit)))

    fatal = bool(errors)

    # --- 5. 班组汇总（平局班组保留）---
    crew_stats = OrderedDict()
    for area in loaded.areas:
        for crew in area.crews:
            crew_stats[(area.area, crew.crew)] = {
                'area': area.area, 'crew': crew.crew,
                'first_version': crew.first_version,
                'ticket_count': 0,
                IMPROVED: 0, REGRESSED: 0, TIE: 0,
                'position_delta': 0}
    for item in outcomes:
        stat = crew_stats[(item.area, item.crew)]
        stat['ticket_count'] += 1
        stat[item.outcome] += 1
        stat['position_delta'] += item.position_delta

    crew_rows = []
    for (area_id, crew_id), stat in crew_stats.items():
        crew_rows.append({
            'area': area_id, 'crew': crew_id,
            'first_version': stat['first_version'],
            'ticket_count': stat['ticket_count'],
            'improved': stat[IMPROVED], 'regressed': stat[REGRESSED],
            'ties': stat[TIE],
            'net_improvement_minus_regression':
                stat[IMPROVED] - stat[REGRESSED],
            'position_delta': stat['position_delta']})

    area_rows = []
    for area_id in area_order:
        rows = [row for row in crew_rows if row['area'] == area_id]
        area_rows.append({
            'area': area_id,
            'crew_count': len(rows),
            'new_first_quota': quota_by_area.get(area_id),
            'actual_new_first': sum(
                1 for row in rows if row['first_version'] == NEW),
            'improved': sum(row['improved'] for row in rows),
            'regressed': sum(row['regressed'] for row in rows),
            'ties': sum(row['ties'] for row in rows),
            'net_improvement_minus_regression':
                sum(row['net_improvement_minus_regression'] for row in rows)})

    # --- 6. 精确随机化推断（对照满足各区配额的全部等可能分配）---
    totals = {
        'ticket_count': len(outcomes),
        'improved': sum(1 for o in outcomes if o.outcome == IMPROVED),
        'regressed': sum(1 for o in outcomes if o.outcome == REGRESSED),
        'ties': sum(1 for o in outcomes if o.outcome == TIE),
        'net_improvement_minus_regression':
            sum(1 for o in outcomes if o.outcome == IMPROVED)
            - sum(1 for o in outcomes if o.outcome == REGRESSED)}

    randomization = _build_randomization(
        area_rows, crew_rows, fatal,
        totals['net_improvement_minus_regression'])

    observed = randomization['observed_net_improvement']
    decision = 'inconclusive'
    decision_reason = '存在登记或数据错误，本轮无可换版结论' if fatal else None
    if not fatal and randomization['two_sided_p'] is None:
        decision_reason = '没有形成满足展示顺序配额的合法对照空间，本轮无可换版结论'
    elif not fatal:
        meets_gain = observed >= loaded.min_net_improvement
        meets_p = randomization['two_sided_p'] <= loaded.two_sided_threshold
        if meets_gain and meets_p:
            decision = 'switch_allowed'
            decision_reason = (
                f'观测净改善 {observed} 不低于下限 {loaded.min_net_improvement}，'
                f'且双侧概率 {randomization["two_sided_p"]:.6g} 不高于阈值 '
                f'{loaded.two_sided_threshold:.6g}')
        else:
            decision = 'switch_rejected'
            reasons = []
            if not meets_gain:
                reasons.append(
                    f'观测净改善 {observed} 低于正数下限 '
                    f'{loaded.min_net_improvement}')
            if not meets_p:
                reasons.append(
                    f'双侧概率 {randomization["two_sided_p"]:.6g} 高于阈值 '
                    f'{loaded.two_sided_threshold:.6g}')
            decision_reason = '；'.join(reasons)

    return {
        'round_id': loaded.round_id,
        'decision': decision,
        'decision_reason': decision_reason,
        'thresholds': {
            'min_net_improvement': loaded.min_net_improvement,
            'two_sided_p': loaded.two_sided_threshold,
            'grade_floor': GRADE_FLOOR},
        'totals': totals,
        'areas': area_rows,
        'crews': crew_rows,
        'tickets': [_ticket_row(item) for item in outcomes],
        'randomization': randomization,
        'errors': [error.as_dict() for error in errors]}


def _ticket_row(item):
    return {
        'ticket_id': item.ticket_id, 'area': item.area, 'crew': item.crew,
        'depth': item.depth,
        'new_version': {
            'first': item.first_version == NEW,
            'found_grade_at_least_2': item.new_hit},
        'old_version': {
            'first': item.first_version == OLD,
            'found_grade_at_least_2': item.old_hit},
        'first_view': {'version': item.first_version, 'hit': item.first_hit},
        'second_view': {'version': item.second_version, 'hit': item.second_hit},
        'outcome': item.outcome,
        'delta': item.delta,
        'position_delta': item.position_delta}


def _build_randomization(area_rows, crew_rows, fatal, observed):
    """组装随机化推断结果；致命错误时仍给出登记层面的分配空间规模。

    ``observed`` 是实测轮次净改善（改善工单数减退步工单数），
    不使用班组位置贡献之和：平局工单的位置差异不改变换版净改善。
    """
    allocation = LegalAllocation.build(area_rows, crew_rows)
    result = exact_randomization(allocation, observed=observed)
    result['fatal_errors_present'] = fatal
    return result


def swap_versions(payload):
    """交换全轮新旧版身份，用于复核改善/退步互换而双侧概率不变。

    输入为与 :func:`~tidefurnace_search.switchreport.loader.parse_input`
    相同结构的纯数据，返回深拷贝并交换 ``version`` 与 ``first_version``。
    """
    swapped = _deep_copy(payload)
    for area in swapped.get('areas', []):
        for crew in area.get('crews', []):
            if crew.get('first_version') in (NEW, '新版'):
                crew['first_version'] = OLD
            elif crew.get('first_version') in (OLD, '旧版'):
                crew['first_version'] = NEW
    for record in swapped.get('results', []):
        if record.get('version') in (NEW, '新版'):
            record['version'] = OLD
        elif record.get('version') in (OLD, '旧版'):
            record['version'] = NEW
    return swapped


def _deep_copy(value):
    if isinstance(value, dict):
        return {key: _deep_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_deep_copy(item) for item in value]
    return value
