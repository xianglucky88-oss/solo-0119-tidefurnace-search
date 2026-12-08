"""一轮覆盖 32 个班组、2000 条工单的盲试验收与精确计数交叉验证。"""

import itertools
import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tidefurnace_search.switchreport import build_report, parse_input, swap_versions
from tidefurnace_search.switchreport.randomization import (
    AreaTerm,
    CrewTerm,
    LegalAllocation,
    exact_randomization,
)
from tests.builders import graded_ranking, make_payload, result, shuffled

DEPTH = 5
AREA_SIZES = (6, 8, 10, 8)  # 合计 32 个班组
TOTAL_TICKETS = 2000


def _grading(pattern, notice_index):
    """确定性等级：深度内的非信号位置只给 0/1 级，保证全部已审阅。"""
    return (notice_index + pattern) % 2


def build_acceptance_payload(seed=17, signal=0.65):
    """生成 32 班组 2000 工单数据。

    signal 控制新版相对旧版在深度内拿到等级 ≥2 的概率优势，
    等级与名次由确定性公式给出，保证可重复。
    """
    rng_state = [seed]

    def rng():
        x = rng_state[0]
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        rng_state[0] = x
        return x / 0x7FFFFFFF

    areas = []
    results = []
    ticket_counter = 0
    for area_index, size in enumerate(AREA_SIZES):
        quota = size // 2
        share = TOTAL_TICKETS // len(AREA_SIZES)
        area_start = area_index * share
        area_end = area_start + share if area_index < len(AREA_SIZES) - 1 \
            else TOTAL_TICKETS
        area_ticket_ids = list(range(area_start, area_end))
        crews = []
        for crew_index in range(size):
            first = 'new' if crew_index < quota else 'old'
            owned = area_ticket_ids[crew_index::size]
            crew_tickets = []
            for ticket_index in owned:
                ticket_id = f'WO-{ticket_index:04d}'
                crew_tickets.append((ticket_id, DEPTH, 'K6', 'crew',
                                     f'查询 {ticket_index}'))
                new_hit = rng() < signal
                old_hit = rng() < 0.45
                new_grades = [
                    (f'N-{ticket_index}-{i}',
                     2 if (new_hit and i == 0) else _grading(1, i))
                    for i in range(DEPTH)]
                old_grades = [
                    (f'O-{ticket_index}-{i}',
                     2 if (old_hit and i == 0) else _grading(3, i))
                    for i in range(DEPTH)]
                results.append(result(ticket_id, 'new',
                                      graded_ranking(new_grades)))
                results.append(result(ticket_id, 'old',
                                      graded_ranking(old_grades)))
                ticket_counter += 1
            crews.append((f'C-{area_index}-{crew_index}', first, crew_tickets))
        areas.append((f'AREA-{area_index}', quota, crews))
    payload = make_payload(areas, results, min_gain=120, p_threshold=0.05)
    return payload


class AcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = build_acceptance_payload()
        cls.report = build_report(parse_input(cls.payload))

    def test_scale_and_no_errors(self):
        self.assertEqual(
            sum(area['crew_count'] for area in self.report['areas']), 32)
        self.assertEqual(self.report['totals']['ticket_count'], TOTAL_TICKETS)
        self.assertEqual(len(self.report['tickets']), TOTAL_TICKETS)
        self.assertEqual(self.report['errors'], [])
        for area in self.report['areas']:
            self.assertEqual(
                area['actual_new_first'], area['new_first_quota'])
            self.assertEqual(area['crew_count'] % 2, 0)

    def test_exact_allocation_counts(self):
        rnd = self.report['randomization']
        expected_total = 1
        for size in AREA_SIZES:
            expected_total *= _comb(size, size // 2)
        self.assertEqual(rnd['legal_allocation_total'], expected_total)
        # 32 班组分四区的合法分配空间达数千万，全枚举不可行，必须走精确 DP。
        self.assertGreater(rnd['legal_allocation_total'], 10 ** 7)
        # 分布概率必须归一到合法分配总数。
        self.assertEqual(
            sum(item['allocations'] for item in rnd['distribution']),
            expected_total)
        # 对称分布：每个净改善值的计数关于 0 对称。
        counts = {item['net_improvement']: item['allocations']
                  for item in rnd['distribution']}
        for value, count in counts.items():
            self.assertEqual(counts.get(-value, 0), count)
        numerator, denominator = map(int, rnd['two_sided_p_fraction'].split('/'))
        # 报告给出的是约分分數，交叉验证其比值恰为极端数/合法总数。
        self.assertEqual(
            numerator * rnd['legal_allocation_total'],
            denominator * rnd['extreme_allocation_count'])
        self.assertAlmostEqual(
            rnd['two_sided_p'],
            rnd['extreme_allocation_count'] / rnd['legal_allocation_total'])

    def test_observed_matches_ticket_tally(self):
        rnd = self.report['randomization']
        self.assertEqual(
            rnd['observed_net_improvement'],
            self.report['totals']['net_improvement_minus_regression'])
        self.assertGreater(rnd['observed_net_improvement'], 0)

    def test_decision_consistency(self):
        # 强信号轮次：净改善越下限且双侧概率达标才允许换版。
        rnd = self.report['randomization']
        meets_gain = (rnd['observed_net_improvement']
                      >= self.report['thresholds']['min_net_improvement'])
        meets_p = rnd['two_sided_p'] <= self.report['thresholds']['two_sided_p']
        if meets_gain and meets_p:
            self.assertEqual(self.report['decision'], 'switch_allowed')
        else:
            self.assertEqual(self.report['decision'], 'switch_rejected')

    def test_delivery_shuffle_invariance_at_scale(self):
        baseline = self.report
        reordered = shuffled(self.payload, 99)
        for index, record in enumerate(reordered['results']):
            record['delivery'] = f'part-{index % 7}'
        candidate = build_report(parse_input(reordered))
        self.assertEqual(candidate['errors'], [])
        self.assertEqual(candidate['decision'], baseline['decision'])
        self.assertEqual(candidate['randomization'], baseline['randomization'])
        self.assertEqual(candidate['totals'], baseline['totals'])
        self.assertEqual(
            sorted((row['ticket_id'], row['outcome'])
                   for row in candidate['tickets']),
            sorted((row['ticket_id'], row['outcome'])
                   for row in baseline['tickets']))

    def test_version_swap_at_scale(self):
        swapped = build_report(parse_input(swap_versions(self.payload)))
        self.assertEqual(
            swapped['randomization']['two_sided_p_fraction'],
            self.report['randomization']['two_sided_p_fraction'])
        self.assertEqual(
            swapped['totals']['improved'], self.report['totals']['regressed'])
        self.assertEqual(
            swapped['randomization']['observed_net_improvement'],
            -self.report['randomization']['observed_net_improvement'])

    def test_runtime_is_tractable(self):
        # 精确动态规划在整轮规模上应是秒级以内的纯整数运算。
        import time
        start = time.perf_counter()
        build_report(parse_input(build_acceptance_payload(seed=3)))
        self.assertLess(time.perf_counter() - start, 10.0)


class BruteForceCrossCheck(unittest.TestCase):
    """用小规模全枚举核对动态规划给出的极端分配数与总数。"""

    def brute_force(self, area_terms, observed, quota_overrides=None):
        quota_overrides = quota_overrides or {}
        spaces = []
        for area in area_terms:
            quota = quota_overrides.get(area.area, len(area.crew_terms) // 2)
            indices = range(len(area.crew_terms))
            spaces.append(list(combinations(indices, quota)))
        total = 0
        extreme = 0
        distribution = {}
        for choices in itertools.product(*spaces):
            value = 0
            for area, flipped in zip(area_terms, choices):
                flipped_set = set(flipped)
                for index, term in enumerate(area.crew_terms):
                    value += -term.d if index in flipped_set else term.d
            total += 1
            distribution[value] = distribution.get(value, 0) + 1
            if abs(value) >= abs(observed):
                extreme += 1
        return total, extreme, distribution

    def test_matches_enumeration(self):
        for d_values in (
            ((1, -1, 2, 0), (3, -2)),
            ((1, 1, 1, 1), (0, 0, 0, 0, 0, 0)),
            ((2, -3, 1, -1, 4, -2), (1, 1)),
        ):
            areas = []
            for area_index, values in enumerate(d_values):
                terms = tuple(
                    CrewTerm(f'A{area_index}', f'C{i}', d)
                    for i, d in enumerate(values))
                areas.append(AreaTerm(
                    f'A{area_index}', len(terms), len(terms) // 2, terms))
            allocation = LegalAllocation(tuple(areas))
            observed = sum(term.d for area in areas for term in area.crew_terms)
            result = exact_randomization(allocation, observed=observed)
            total, extreme, distribution = self.brute_force(areas, observed)
            self.assertEqual(result['legal_allocation_total'], total)
            self.assertEqual(result['extreme_allocation_count'], extreme)
            dp_distribution = {
                item['net_improvement']: item['allocations']
                for item in result['distribution']}
            self.assertEqual(dp_distribution, distribution)

    def test_end_to_end_small_round_matches_brute_force(self):
        # 两个试验区各 4 个班组，每班组 1 条工单，手工设定命中模式。
        new_hits = [True, True, False, False, True, False, False, True]
        old_hits = [False, False, True, False, False, False, True, False]
        first = ['new', 'new', 'old', 'old',
                 'new', 'old', 'old', 'new']
        areas = []
        results = []
        for index in range(8):
            area_id = 'A0' if index < 4 else 'A1'
            ticket_id = f'T{index}'
            areas.append((area_id, ticket_id, first[index]))
            new_grades = [(f'N{index}1', 2 if new_hits[index] else 1)]
            old_grades = [(f'O{index}1', 2 if old_hits[index] else 1)]
            results.append(result(ticket_id, 'new', graded_ranking(new_grades)))
            results.append(result(ticket_id, 'old', graded_ranking(old_grades)))
        grouped = []
        for area_id in ('A0', 'A1'):
            crews = []
            for area, ticket_id, version in areas:
                if area == area_id:
                    crew_id = f'{area_id}-{ticket_id}'
                    crews.append((crew_id, version,
                                  [(ticket_id, 1, 'K6', 'crew', 'q')]))
            grouped.append((area_id, 2, crews))
        payload = make_payload(grouped, results, default_depth=1)
        report = build_report(parse_input(payload))
        self.assertEqual(report['errors'], [])
        # 直接按班组 position_delta 重建穷举输入。
        area_terms = []
        for area_row in report['areas']:
            terms = tuple(
                CrewTerm(row['area'], row['crew'], row['position_delta'])
                for row in report['crews'] if row['area'] == area_row['area'])
            area_terms.append(AreaTerm(
                area_row['area'], len(terms),
                area_row['new_first_quota'], terms))
        observed = report['randomization']['observed_net_improvement']
        total, extreme, _ = self.brute_force(area_terms, observed)
        self.assertEqual(
            report['randomization']['legal_allocation_total'], total)
        self.assertEqual(
            report['randomization']['extreme_allocation_count'], extreme)


def _comb(n, k):
    from math import comb
    return comb(n, k)


if __name__ == '__main__':
    unittest.main()
