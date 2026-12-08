"""用蒙特卡洛抽样独立核对精确随机化概率的口径。"""

import random
import sys
import unittest
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tidefurnace_search.switchreport.randomization import (
    AreaTerm,
    CrewTerm,
    LegalAllocation,
    exact_randomization,
)


def _allocation(area_terms, rng):
    """按各区配额均匀抽样一个合法分配，返回该分配的轮次净改善。"""
    value = 0
    for area in area_terms:
        flipped = set(rng.sample(
            range(len(area.crew_terms)), area.quota))
        for index, term in enumerate(area.crew_terms):
            value += -term.d if index in flipped else term.d
    return value


class MonteCarloChecks(unittest.TestCase):
    def test_exact_p_matches_monte_carlo(self):
        area_terms = (
            AreaTerm('A', 6, 3, tuple(
                CrewTerm('A', f'C{i}', d)
                for i, d in enumerate((2, -1, 3, 0, -2, 1)))),
            AreaTerm('B', 4, 2, tuple(
                CrewTerm('B', f'C{i}', d)
                for i, d in enumerate((1, 1, -3, 2)))),
        )
        allocation = LegalAllocation(area_terms)
        exact = exact_randomization(allocation)
        observed = exact['observed_net_improvement']

        rng = random.Random(20261208)
        draws = 60000
        extreme = 0
        for _ in range(draws):
            if abs(_allocation(area_terms, rng)) >= abs(observed):
                extreme += 1
        estimate = extreme / draws
        # 抽样标准误约 sqrt(p(1-p)/n)，给 4 个标准误的容差，避免偶发抖动。
        margin = 4 * (estimate * (1 - estimate) / draws) ** 0.5 + 1e-9
        self.assertAlmostEqual(
            estimate, exact['two_sided_p'], delta=margin)

    def test_allocation_space_size_is_product_of_combinations(self):
        area_terms = (
            AreaTerm('A', 6, 3, tuple(CrewTerm('A', f'C{i}', i - 2)
                                      for i in range(6))),
            AreaTerm('B', 8, 4, tuple(CrewTerm('B', f'C{i}', i % 3 - 1)
                                      for i in range(8))),
        )
        allocation = LegalAllocation(area_terms)
        expected = (len(list(combinations(range(6), 3)))
                    * len(list(combinations(range(8), 4))))
        self.assertEqual(
            allocation.total_legal_allocations(), expected)
        result = exact_randomization(allocation)
        self.assertEqual(
            sum(item['allocations'] for item in result['distribution']),
            expected)


if __name__ == '__main__':
    unittest.main()
