"""满足各试验区展示顺序配额的精确随机化推断。

对照范围
--------
每个试验区 A 有 n_A 个班组，其中恰有 q_A 个班组“新版先看”。在原假设下
该试验区内所有 ``C(n_A, q_A)`` 种选法等可能，各试验区独立，因此合法
分配总数为各区组合数之积。

对班组 b 记 d_b 为实测顺序下“先看位置命中数减后看位置命中数”（对班组
内工单求和）。把班组 b 翻转为相反顺序后，它对轮次净改善的贡献由 d_b
变为 -d_b。若区 A 内翻转集合为 F，区贡献为

    sum_b d_b - 2 * sum_{b in F} d_b

全部合法分配的轮次净改善分布用子集和动态规划精确计数，不做蒙特卡洛近似。
"""

from dataclasses import dataclass
from fractions import Fraction
from math import comb


@dataclass(frozen=True)
class CrewTerm:
    area: str
    crew: str
    d: int


@dataclass(frozen=True)
class AreaTerm:
    area: str
    n_crews: int
    quota: int | None
    crew_terms: tuple[CrewTerm, ...]


@dataclass(frozen=True)
class LegalAllocation:
    areas: tuple[AreaTerm, ...]

    @staticmethod
    def build(area_rows, crew_rows):
        terms_by_area = {}
        for row in crew_rows:
            terms_by_area.setdefault(row['area'], []).append(CrewTerm(
                row['area'], row['crew'], row['position_delta']))
        areas = []
        for row in area_rows:
            areas.append(AreaTerm(
                row['area'], row['crew_count'], row['new_first_quota'],
                tuple(terms_by_area.get(row['area'], ()))))
        return LegalAllocation(tuple(areas))

    def total_legal_allocations(self):
        if not self.areas:
            return 0
        total = 1
        for area in self.areas:
            if area.quota is None:
                # 配额无法确定时不具备合法对照空间，交由错误流程处理。
                return None
            total *= comb(area.n_crews, area.quota)
        return total


def _area_distribution(area):
    """返回区内配额约束下 {净改善值: 分配数} 的精确计数。

    对班组 b 令 d_b 为实测顺序下“先看命中减后看命中”的班组内工单合计。
    某合法分配中班组 b 若保持实测顺序，贡献 d_b；若展示顺序翻转，
    贡献 -d_b。动态规划逐层枚举班组，``dist[k]`` 记录恰有 k 个班组
    翻转时各贡献值的分配数，最后只保留满足翻转配额的层。
    """
    quota = area.quota
    if quota is None:
        return None
    terms = area.crew_terms
    # dist[k]：处理完若干班组后，恰翻转 k 个班组的 {贡献值: 分配数}。
    dist = [{0: 1}]
    for term in terms:
        next_dist = [{} for _ in range(len(dist) + 1)]
        for k, layer in enumerate(dist):
            for value, count in layer.items():
                kept = value + term.d
                next_dist[k][kept] = next_dist[k].get(kept, 0) + count
                flipped = value - term.d
                next_dist[k + 1][flipped] = \
                    next_dist[k + 1].get(flipped, 0) + count
        dist = next_dist
    return dict(dist[quota])


def _merge(distribution, area_distribution):
    if distribution is None:
        return dict(area_distribution)
    merged = {}
    for left_value, left_count in distribution.items():
        for right_value, right_count in area_distribution.items():
            value = left_value + right_value
            merged[value] = merged.get(value, 0) + left_count * right_count
    return merged


def exact_randomization(allocation, observed=None):
    """计算实测净改善的双侧随机化概率及确切极端分配数。

    极端分配按 |净改善| >= |实测净改善| 计，绝对值恰好相等的分配同样计入。
    """
    total = allocation.total_legal_allocations()
    distribution = None
    for area in allocation.areas:
        area_distribution = _area_distribution(area)
        if area_distribution is None:
            distribution = None
            break
        distribution = _merge(distribution, area_distribution)

    if total is None or not total or distribution is None:
        return {
            'observed_net_improvement': observed,
            # total == 0（空轮次）时保留 0；配额失效（None）时整体不可用。
            'legal_allocation_total': total,
            'extreme_allocation_count': None,
            'two_sided_p': None,
            'two_sided_p_fraction': None,
            'distribution': []}

    if observed is None:
        # 实测分配（无翻转）下的轮次净改善即各区 d_b 之和。
        observed = sum(
            term.d for area in allocation.areas for term in area.crew_terms)

    extreme = sum(count for value, count in distribution.items()
                  if abs(value) >= abs(observed))
    probability = Fraction(extreme, total)
    support = [{'net_improvement': value, 'allocations': distribution[value]}
               for value in sorted(distribution)]
    return {
        'observed_net_improvement': observed,
        'legal_allocation_total': total,
        'extreme_allocation_count': extreme,
        'two_sided_p': float(probability),
        'two_sided_p_fraction': f'{probability.numerator}/{probability.denominator}',
        'distribution': support}
