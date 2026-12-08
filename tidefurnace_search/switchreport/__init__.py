"""同一轮盲试的换版报告。"""

from .engine import build_report, swap_versions
from .loader import parse_input
from .randomization import LegalAllocation, exact_randomization

__all__ = [
    'build_report', 'swap_versions', 'parse_input',
    'LegalAllocation', 'exact_randomization',
]


def run_switch_report(payload):
    """一次性解析输入并生成换版报告（纯数据进、纯数据出）。"""
    return build_report(parse_input(payload))
