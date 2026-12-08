"""测试用换版盲试数据构造器，生成确定性的登记与结果数据。"""

import copy


def notice(notice_id, grade, rank=None):
    entry = {'notice_id': notice_id, 'grade': grade}
    if rank is not None:
        entry['rank'] = rank
    return entry


def make_payload(areas, results, min_gain=1, p_threshold=0.05,
                 default_depth=None, round_id='R-1'):
    """areas: [(area_id, quota_or_None, [(crew_id, first, [ticket_id...])])]"""
    payload = {
        'round_id': round_id,
        'default_depth': default_depth,
        'thresholds': {
            'min_net_improvement': min_gain,
            'two_sided_p': p_threshold},
        'areas': [],
        'results': list(results),
    }
    for area_id, quota, crews in areas:
        area = {'area_id': area_id, 'crews': []}
        if quota is not None:
            area['new_first_quota'] = quota
        for crew_id, first, tickets in crews:
            area['crews'].append({
                'crew_id': crew_id, 'first_version': first,
                'tickets': [
                    {'ticket_id': ticket_id, 'depth': depth,
                     'model': model, 'role': role, 'text': text}
                    for ticket_id, depth, model, role, text in tickets]})
        payload['areas'].append(area)
    return payload


def ticket_entry(ticket_id, depth=3, model='K6', role='crew', text='同文查询'):
    return ticket_id, depth, model, role, text


def result(ticket_id, version, notice_entries, score=None, delivery=None):
    record = {'ticket_id': ticket_id, 'version': version,
              'ranking': [
                  dict(entry) if 'rank' in entry else
                  {'notice_id': entry['notice_id'], 'grade': entry['grade'],
                   'rank': index + 1}
                  for index, entry in enumerate(notice_entries)]}
    if score is not None:
        record['score'] = score
    if delivery is not None:
        record['delivery'] = delivery
    return record


def graded_ranking(grades):
    """按 (通告编号, 等级) 列表生成从 1 开始的连续排名。"""
    return [{'notice_id': notice_id, 'grade': grade, 'rank': index + 1}
            for index, (notice_id, grade) in enumerate(grades)]


def shuffled(payload, seed):
    """返回打乱区域、班组、工单与结果顺序后的深拷贝。"""
    shuffled_payload = copy.deepcopy(payload)
    rng = _DeterministicRng(seed)
    rng.shuffle(shuffled_payload['areas'])
    for area in shuffled_payload['areas']:
        rng.shuffle(area['crews'])
        for crew in area['crews']:
            rng.shuffle(crew['tickets'])
    rng.shuffle(shuffled_payload['results'])
    return shuffled_payload


class _DeterministicRng:
    def __init__(self, seed):
        self.state = seed & 0xFFFFFFFF

    def _next(self):
        # 无需随机安全性的确定性洗牌（xorshift32）。
        x = self.state
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= (x >> 17) & 0xFFFFFFFF
        x ^= (x << 5) & 0xFFFFFFFF
        self.state = x & 0xFFFFFFFF
        return self.state

    def shuffle(self, items):
        for index in range(len(items) - 1, 0, -1):
            target = self._next() % (index + 1)
            items[index], items[target] = items[target], items[index]
