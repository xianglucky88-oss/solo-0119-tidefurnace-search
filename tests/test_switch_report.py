"""换版报告核心规则测试：逐工单判定、平局班组、配额与各类错误。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tidefurnace_search.switchreport import build_report, parse_input, swap_versions
from tests.builders import (
    graded_ranking,
    make_payload,
    notice,
    result,
    shuffled,
    ticket_entry,
)


def hit_ranking(prefix, depth, hit):
    """前 depth 名等级 2（命中）或等级 1（未命中），后续补足长度。"""
    grades = [(f'{prefix}-{i}', 2 if hit else 1) for i in range(depth)]
    return graded_ranking(grades)


def simple_payload(new_hits, old_hits, first_versions, depth=3,
                   areas=None, min_gain=1, p_threshold=0.05):
    """每个班组一条工单；new_hits/old_hits 按班组顺序给布尔值。"""
    if areas is None:
        crews = []
        for index, (new_hit, old_hit, first) in enumerate(
                zip(new_hits, old_hits, first_versions)):
            crews.append((
                f'C{index}', first,
                [ticket_entry(f'T{index}', depth)]))
        areas = [('A1', len(crews) // 2, crews)]
    results = []
    ticket_index = 0
    for _, _, crews_in_area in areas:
        for _, _, tickets in crews_in_area:
            for ticket_id, _, _, _, _ in tickets:
                results.append(result(
                    ticket_id, 'new',
                    hit_ranking(f'N{ticket_index}', depth,
                                new_hits[ticket_index])))
                results.append(result(
                    ticket_id, 'old',
                    hit_ranking(f'O{ticket_index}', depth,
                                old_hits[ticket_index])))
                ticket_index += 1
    return make_payload(areas, results, min_gain, p_threshold)


class TicketOutcomeTests(unittest.TestCase):
    def test_each_outcome_classification(self):
        payload = simple_payload(
            new_hits=[True, False, True, False],
            old_hits=[False, True, True, False],
            first_versions=['new', 'new', 'old', 'old'])
        report = build_report(parse_input(payload))
        outcomes = {row['ticket_id']: row['outcome']
                    for row in report['tickets']}
        self.assertEqual(
            [outcomes['T0'], outcomes['T1'], outcomes['T2'], outcomes['T3']],
            ['improved', 'regressed', 'tie', 'tie'])
        for row in report['tickets']:
            if row['ticket_id'] == 'T0':
                self.assertTrue(row['new_version']['found_grade_at_least_2'])
                self.assertFalse(row['old_version']['found_grade_at_least_2'])
                self.assertEqual(row['delta'], 1)

    def test_depth_boundary_grade_one_does_not_hit(self):
        low = result('T0', 'new', graded_ranking([('N1', 1), ('N2', 0)]))
        high = result('T0', 'old', graded_ranking([('O1', 3), ('O2', 2)]))
        payload = make_payload(
            [('A1', 1, [('C0', 'new', [ticket_entry('T0', 2)])])],
            [low, high])
        report = build_report(parse_input(payload))
        row = report['tickets'][0]
        self.assertFalse(row['new_version']['found_grade_at_least_2'])
        self.assertTrue(row['old_version']['found_grade_at_least_2'])
        self.assertEqual(row['outcome'], 'regressed')

    def test_beyond_depth_grade_two_ignored(self):
        new = result('T0', 'new', graded_ranking([('N1', 1), ('N2', 2)]))
        old = result('T0', 'old', graded_ranking([('O1', 1), ('O2', 1)]))
        payload = make_payload(
            [('A1', 1, [('C0', 'new', [ticket_entry('T0', 1)])])],
            [new, old])
        report = build_report(parse_input(payload))
        row = report['tickets'][0]
        self.assertFalse(row['new_version']['found_grade_at_least_2'])
        self.assertEqual(row['outcome'], 'tie')

    def test_same_text_different_model_role_are_independent(self):
        crews = [
            ('C0', 'new', [
                ('T-K6', 2, 'K6', 'crew', '同文查询'),
                ('T-J1', 2, 'J1', 'lead', '同文查询')])]
        results = [
            result('T-K6', 'new', graded_ranking([('N1', 2), ('N2', 1)])),
            result('T-K6', 'old', graded_ranking([('O1', 1), ('O2', 1)])),
            result('T-J1', 'new', graded_ranking([('N1', 1), ('N2', 1)])),
            result('T-J1', 'old', graded_ranking([('O1', 2), ('O2', 1)])),
        ]
        payload = make_payload([('A1', 1, crews)], results)
        report = build_report(parse_input(payload))
        outcomes = {row['ticket_id']: row['outcome']
                    for row in report['tickets']}
        self.assertEqual(outcomes['T-K6'], 'improved')
        self.assertEqual(outcomes['T-J1'], 'regressed')
        self.assertEqual(report['totals']['ticket_count'], 2)


class CrewAndTotalTests(unittest.TestCase):
    def test_tie_crews_retained_and_net_difference(self):
        payload = simple_payload(
            new_hits=[True, False, False, False],
            old_hits=[False, False, False, False],
            first_versions=['new', 'new', 'old', 'old'])
        report = build_report(parse_input(payload))
        self.assertEqual(len(report['crews']), 4)
        tie_crew = next(row for row in report['crews'] if row['crew'] == 'C2')
        self.assertEqual(tie_crew['ties'], 1)
        self.assertEqual(tie_crew['net_improvement_minus_regression'], 0)
        self.assertEqual(
            report['totals']['net_improvement_minus_regression'], 1)
        self.assertEqual(report['totals']['improved'], 1)
        self.assertEqual(report['totals']['regressed'], 0)
        self.assertEqual(report['totals']['ties'], 3)

    def test_position_delta_reflects_first_minus_second(self):
        # C0/C1 先看新版，C2/C3 先看旧版；只有 C0、C2 的工单出现命中差异。
        payload = simple_payload(
            new_hits=[True, False, True, False],
            old_hits=[False, False, False, False],
            first_versions=['new', 'new', 'old', 'old'])
        report = build_report(parse_input(payload))
        deltas = {row['crew']: row['position_delta']
                  for row in report['crews']}
        # C0 先看新版命中 => +1；C2 先看旧版未命中、后看新版命中 => -1；
        # 其余班组两版都未命中，位置贡献为 0（平局班组仍保留）。
        self.assertEqual(deltas['C0'], 1)
        self.assertEqual(deltas['C2'], -1)
        self.assertEqual(deltas['C1'], 0)
        self.assertEqual(deltas['C3'], 0)


class RandomizationTests(unittest.TestCase):
    def test_two_crew_half_quota_tie_ticket(self):
        # 配额 1：一个新版先看（改善，d=+1）、一个旧版先看（平局，d=0）。
        payload = simple_payload(
            new_hits=[True, False], old_hits=[False, False],
            first_versions=['new', 'old'])
        report = build_report(parse_input(payload))
        rnd = report['randomization']
        self.assertEqual(rnd['legal_allocation_total'], 2)
        # 实测轮次净改善为 1（1 个改善工单、0 个退步工单）。
        self.assertEqual(rnd['observed_net_improvement'], 1)
        # 另一个合法分配把 d=+1 的班组翻转，净改善变为 -1；
        # |S|>=1 使两个分配都计入极端，双侧概率为 1。
        self.assertEqual(rnd['extreme_allocation_count'], 2)
        self.assertEqual(rnd['two_sided_p_fraction'], '1/1')
        self.assertEqual(rnd['two_sided_p'], 1.0)

    def test_decision_thresholds(self):
        # 4 个班组全部改善（d=+1），配额 2：C(4,2)=6，|S|>=4 的极端分配 2 个。
        payload = simple_payload(
            new_hits=[True] * 4, old_hits=[False] * 4,
            first_versions=['new', 'new', 'old', 'old'],
            min_gain=4, p_threshold=0.5)
        report = build_report(parse_input(payload))
        self.assertEqual(
            report['randomization']['legal_allocation_total'], 6)
        self.assertEqual(
            report['randomization']['extreme_allocation_count'], 2)
        self.assertEqual(report['decision'], 'switch_allowed')

        strict = simple_payload(
            new_hits=[True] * 4, old_hits=[False] * 4,
            first_versions=['new', 'new', 'old', 'old'],
            min_gain=5, p_threshold=0.5)
        strict_report = build_report(parse_input(strict))
        self.assertEqual(strict_report['decision'], 'switch_rejected')
        self.assertIn('低于正数下限',
                      strict_report['decision_reason'])

        loose_p = simple_payload(
            new_hits=[True] * 4, old_hits=[False] * 4,
            first_versions=['new', 'new', 'old', 'old'],
            min_gain=1, p_threshold=0.2)
        p_report = build_report(parse_input(loose_p))
        self.assertEqual(p_report['decision'], 'switch_rejected')
        self.assertIn('高于阈值', p_report['decision_reason'])

    def test_extreme_includes_equal_absolute_value(self):
        # 4 个班组 d 均为 +1，配额 2：6 个合法分配的净改善为 -4/-2/0/2/4，
        # 实测 S=4（4 个改善工单），|S|>=4 的分配为 S=±4 共 2 个，
        # 绝对值恰好相等的分配同样计入。
        payload = simple_payload(
            new_hits=[True] * 4, old_hits=[False] * 4,
            first_versions=['new', 'new', 'old', 'old'])
        report = build_report(parse_input(payload))
        rnd = report['randomization']
        self.assertEqual(rnd['observed_net_improvement'], 4)
        self.assertEqual(rnd['extreme_allocation_count'], 2)
        self.assertEqual(rnd['legal_allocation_total'], 6)
        self.assertEqual(rnd['two_sided_p_fraction'], '1/3')
        self.assertEqual(
            sum(item['allocations'] for item in rnd['distribution']), 6)

    def test_multi_area_product_space(self):
        crews_a = [('A0', 'new', [ticket_entry('TA0')]),
                   ('A1', 'old', [ticket_entry('TA1')])]
        crews_b = [('B0', 'new', [ticket_entry('TB0')]),
                   ('B1', 'old', [ticket_entry('TB1')])]
        areas = [('A', 1, crews_a), ('B', 1, crews_b)]
        results = []
        for ticket_id in ('TA0', 'TA1', 'TB0', 'TB1'):
            results.append(result(
                ticket_id, 'new', graded_ranking([('N1', 2), ('N2', 1)])))
            results.append(result(
                ticket_id, 'old', graded_ranking([('O1', 1), ('O2', 1)])))
        payload = make_payload(areas, results)
        report = build_report(parse_input(payload))
        rnd = report['randomization']
        self.assertEqual(rnd['legal_allocation_total'], 4)
        # 每区一新一旧相互抵消，实测 S=0，|S|>=0 使全部 4 个分配都极端。
        self.assertEqual(rnd['observed_net_improvement'], 0)
        self.assertEqual(rnd['extreme_allocation_count'], 4)


class ErrorTests(unittest.TestCase):
    def _base_areas(self, first='new', quota=1):
        return [('A1', quota, [
            ('C0', first, [ticket_entry('T0', 2)]),
            ('C1', 'old', [ticket_entry('T1', 2)])])]

    def _pair(self, ticket_id, new_grades, old_grades):
        return [result(ticket_id, 'new', graded_ranking(new_grades)),
                result(ticket_id, 'old', graded_ranking(old_grades))]

    def test_missing_side_result(self):
        payload = make_payload(
            self._base_areas(),
            [result('T0', 'new', graded_ranking([('N1', 2), ('N2', 1)]))])
        report = build_report(parse_input(payload))
        codes = {error['code'] for error in report['errors']}
        self.assertIn('missing_side_result', codes)
        self.assertEqual(report['decision'], 'inconclusive')

    def test_unreviewed_notice_within_depth(self):
        results = [
            result('T0', 'new', [notice('N1', 2), notice('N2', None)]),
            result('T0', 'old', graded_ranking([('O1', 2), ('O2', 1)])),
            *self._pair('T1', [('N1', 1), ('N2', 1)], [('O1', 1), ('O2', 1)])]
        payload = make_payload(self._base_areas(), results)
        report = build_report(parse_input(payload))
        errors = [e for e in report['errors']
                  if e['code'] == 'unreviewed_notice_within_depth']
        self.assertTrue(errors)
        self.assertEqual(errors[0]['ticket'], 'T0')
        self.assertNotIn('T0', {row['ticket_id'] for row in report['tickets']})

    def test_common_grade_conflict(self):
        results = [
            result('T0', 'new', graded_ranking([('X1', 2), ('X2', 1)])),
            result('T0', 'old', graded_ranking([('X1', 3), ('X2', 1)])),
            *self._pair('T1', [('N1', 1), ('N2', 1)], [('O1', 1), ('O2', 1)])]
        payload = make_payload(self._base_areas(), results)
        report = build_report(parse_input(payload))
        self.assertTrue(any(e['code'] == 'common_grade_conflict'
                            and e['ticket'] == 'T0' for e in report['errors']))
        self.assertNotIn('T0', {row['ticket_id'] for row in report['tickets']})

    def test_malformed_ranking_duplicate_and_gap(self):
        results = [
            result('T0', 'new', [notice('N1', 2), notice('N1', 1)]),
            result('T0', 'old', graded_ranking([('O1', 1), ('O2', 1)])),
            result('T1', 'new', [
                {'notice_id': 'N1', 'grade': 1, 'rank': 1},
                {'notice_id': 'N2', 'grade': 1, 'rank': 3}]),
            result('T1', 'old', graded_ranking([('O1', 1), ('O2', 1)]))]
        report = build_report(parse_input(make_payload(self._base_areas(), results)))
        codes = {e['code'] for e in report['errors']}
        self.assertIn('malformed_ranking', codes)
        self.assertEqual(report['decision'], 'inconclusive')

    def test_order_quota_violation_and_odd_crew_count(self):
        odd = make_payload(
            [('A1', None, [
                ('C0', 'new', [ticket_entry('T0', 1)]),
                ('C1', 'new', [ticket_entry('T1', 1)]),
                ('C2', 'old', [ticket_entry('T2', 1)])])], [])
        odd_report = build_report(parse_input(odd))
        self.assertTrue(any(e['code'] == 'quota_invalid'
                            for e in odd_report['errors']))

        violation = make_payload(
            [('A1', 1, [
                ('C0', 'new', [ticket_entry('T0', 1)]),
                ('C1', 'new', [ticket_entry('T1', 1)])])], [])
        violation_report = build_report(parse_input(violation))
        self.assertTrue(any(e['code'] == 'order_quota_violation'
                            for e in violation_report['errors']))
        self.assertEqual(
            violation_report['randomization']['legal_allocation_total'], 2)

    def test_quota_invalid_leaves_randomization_unavailable(self):
        odd = make_payload(
            [('A1', None, [
                ('C0', 'new', [ticket_entry('T0', 1)]),
                ('C1', 'new', [ticket_entry('T1', 1)]),
                ('C2', 'old', [ticket_entry('T2', 1)])])], [])
        report = build_report(parse_input(odd))
        rnd = report['randomization']
        self.assertIsNone(rnd['legal_allocation_total'])
        self.assertIsNone(rnd['extreme_allocation_count'])
        self.assertIsNone(rnd['two_sided_p'])
        self.assertEqual(rnd['distribution'], [])
        self.assertEqual(report['decision'], 'inconclusive')

    def test_unknown_ticket_result_excluded(self):
        results = [
            result('GHOST', 'new', graded_ranking([('N1', 2)])),
            *self._pair('T0', [('N1', 2), ('N2', 1)], [('O1', 1), ('O2', 1)]),
            *self._pair('T1', [('N1', 1), ('N2', 1)], [('O1', 1), ('O2', 1)])]
        report = build_report(parse_input(make_payload(self._base_areas(), results)))
        self.assertTrue(any(e['code'] == 'unknown_ticket'
                            and e['ticket'] == 'GHOST' for e in report['errors']))

    def test_registration_conflict_duplicate_ticket(self):
        payload = make_payload(
            [('A1', 1, [
                ('C0', 'new', [ticket_entry('T0', 2)]),
                ('C1', 'old', [
                    ('T0', 1, 'K6', 'crew', '同文查询'),
                    ticket_entry('T1', 2)])])], [])
        report = build_report(parse_input(payload))
        self.assertTrue(any(e['code'] == 'registration_conflict'
                            and e['ticket'] == 'T0' for e in report['errors']))

    def test_identical_redelivery_is_deduped(self):
        results = self._pair(
            'T0', [('N1', 2), ('N2', 1)], [('O1', 1), ('O2', 1)])
        results += self._pair(
            'T1', [('N1', 1), ('N2', 1)], [('O1', 1), ('O2', 1)])
        # 重发完全相同的记录（甚至拆在不同交付批次）。
        results += [dict(results[0], delivery='batch-2'),
                    dict(results[1], delivery='batch-2')]
        report = build_report(parse_input(make_payload(self._base_areas(), results)))
        self.assertFalse(any(e['code'] == 'registration_conflict'
                             for e in report['errors']))
        self.assertEqual(report['totals']['ticket_count'], 2)


class InvarianceTests(unittest.TestCase):
    def _payload(self):
        return simple_payload(
            new_hits=[True, True, False, False],
            old_hits=[False, False, True, False],
            first_versions=['new', 'new', 'old', 'old'])

    def test_shuffling_and_split_delivery_invariant(self):
        payload = self._payload()
        for record in payload['results']:
            record['delivery'] = 'batch-1'
        baseline = build_report(parse_input(payload))
        for seed in range(5):
            reordered = shuffled(payload, seed)
            # 再把一半记录拆到另一份交付。
            for index, record in enumerate(reordered['results']):
                record['delivery'] = 'batch-2' if index % 2 else 'batch-1'
            candidate = build_report(parse_input(reordered))
            self.assertEqual(
                candidate['decision'], baseline['decision'])
            self.assertEqual(
                candidate['randomization'], baseline['randomization'])
            self.assertEqual(
                sorted((row['ticket_id'], row['outcome'])
                       for row in candidate['tickets']),
                sorted((row['ticket_id'], row['outcome'])
                       for row in baseline['tickets']))
            self.assertEqual(candidate['totals'], baseline['totals'])

    def test_version_swap_flips_outcomes_keeps_p(self):
        payload = self._payload()
        baseline = build_report(parse_input(payload))
        swapped_report = build_report(parse_input(swap_versions(payload)))
        flip = {'improved': 'regressed', 'regressed': 'improved', 'tie': 'tie'}
        base_outcomes = {row['ticket_id']: row['outcome']
                         for row in baseline['tickets']}
        for row in swapped_report['tickets']:
            self.assertEqual(row['outcome'], flip[base_outcomes[row['ticket_id']]])
        self.assertEqual(
            swapped_report['totals']['improved'], baseline['totals']['regressed'])
        self.assertEqual(
            swapped_report['totals']['regressed'], baseline['totals']['improved'])
        self.assertEqual(
            swapped_report['randomization']['two_sided_p'],
            baseline['randomization']['two_sided_p'])
        self.assertEqual(
            swapped_report['randomization']['two_sided_p_fraction'],
            baseline['randomization']['two_sided_p_fraction'])
        self.assertEqual(
            swapped_report['randomization']['extreme_allocation_count'],
            baseline['randomization']['extreme_allocation_count'])
        self.assertEqual(
            swapped_report['randomization']['legal_allocation_total'],
            baseline['randomization']['legal_allocation_total'])
        self.assertEqual(
            swapped_report['randomization']['observed_net_improvement'],
            -baseline['randomization']['observed_net_improvement'])


if __name__ == '__main__':
    unittest.main()
