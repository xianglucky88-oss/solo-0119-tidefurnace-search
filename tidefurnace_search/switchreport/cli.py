"""换版盲试报告命令行：读取登记与结果 JSON，写出报告 JSON 与文本摘要。"""

import argparse
import json
import sys

from .engine import build_report
from .loader import parse_input

_DECISION_TEXT = {
    'switch_allowed': '可换版',
    'switch_rejected': '不予换版',
    'inconclusive': '本轮无可换版结论',
}
_OUTCOME_TEXT = {'improved': '净改善', 'regressed': '净退步', 'tie': '平局'}
_VERSION_TEXT = {'new': '新版', 'old': '旧版'}


def render_text(report):
    lines = []
    lines.append(f"换版盲试报告（轮次：{report['round_id'] or '未命名'}）")
    lines.append(
        f"结论：{_DECISION_TEXT[report['decision']]} —— "
        f"{report['decision_reason'] or ''}")
    totals = report['totals']
    lines.append(
        f"全轮工单 {totals['ticket_count']} 条：净改善 {totals['improved']}，"
        f"净退步 {totals['regressed']}，平局 {totals['ties']}，"
        f"改善比退步多 {totals['net_improvement_minus_regression']} 条")
    lines.append('各试验区：')
    for area in report['areas']:
        lines.append(
            f"  - {area['area']}：班组 {area['crew_count']} 个，"
            f"新版先看 {area['actual_new_first']}/{area['new_first_quota']}，"
            f"改善 {area['improved']}、退步 {area['regressed']}、"
            f"平局 {area['ties']}，改善比退步多 "
            f"{area['net_improvement_minus_regression']} 条")
    lines.append('各班组（含平局班组）：')
    for crew in report['crews']:
        lines.append(
            f"  - {crew['area']}/{crew['crew']}（先看{_VERSION_TEXT[crew['first_version']]}）："
            f"工单 {crew['ticket_count']}，改善 {crew['improved']}、退步 "
            f"{crew['regressed']}、平局 {crew['ties']}，改善比退步多 "
            f"{crew['net_improvement_minus_regression']} 条")
    rnd = report['randomization']
    if rnd['two_sided_p'] is not None:
        lines.append(
            '精确随机化：合法分配总数 '
            f"{rnd['legal_allocation_total']}，极端分配数 "
            f"{rnd['extreme_allocation_count']}，双侧概率 "
            f"{rnd['two_sided_p_fraction']} ≈ {rnd['two_sided_p']:.6g}")
    else:
        lines.append('精确随机化：配额无法确定，未形成合法对照空间')
    if report['errors']:
        lines.append(f"错误 {len(report['errors'])} 条：")
        for error in report['errors']:
            location = '/'.join(
                str(error[key]) for key in ('area', 'crew', 'ticket')
                if error.get(key))
            lines.append(
                f"  - [{error['code']}] {location + '：' if location else ''}"
                f"{error['reason']}")
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='生成同一轮盲试的换版报告')
    parser.add_argument('input', help='登记与结果 JSON 文件（- 表示标准输入）')
    parser.add_argument('-o', '--output', help='报告 JSON 输出路径（缺省输出到标准输出）')
    parser.add_argument('--text', action='store_true', help='同时输出中文文本摘要')
    args = parser.parse_args(argv)

    try:
        if args.input == '-':
            payload = json.load(sys.stdin)
        else:
            with open(args.input, encoding='utf-8') as handle:
                payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print(f'无法读取输入：{exc}', file=sys.stderr)
        return 2

    report = build_report(parse_input(payload))
    rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=False)
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as handle:
            handle.write(rendered)
            handle.write('\n')
    else:
        print(rendered)
    if args.text:
        print(render_text(report))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
