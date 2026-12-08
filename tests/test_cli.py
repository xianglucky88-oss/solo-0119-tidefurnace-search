"""换版报告命令行的端到端测试。"""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tidefurnace_search.switchreport.cli import main, render_text
from tests.builders import graded_ranking, make_payload, result


def _payload():
    results = [
        result('T0', 'new', graded_ranking([('N1', 2), ('N2', 1)])),
        result('T0', 'old', graded_ranking([('O1', 1), ('O2', 1)])),
        result('T1', 'new', graded_ranking([('N1', 1), ('N2', 1)])),
        result('T1', 'old', graded_ranking([('O1', 1), ('O2', 1)])),
    ]
    return make_payload(
        [('A1', 1, [
            ('C0', 'new', [('T0', 2, 'K6', 'crew', 'q')]),
            ('C1', 'old', [('T1', 2, 'K6', 'crew', 'q')])])],
        results)


class CliTests(unittest.TestCase):
    def test_json_to_stdout_and_text_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / 'round.json'
            input_path.write_text(
                json.dumps(_payload(), ensure_ascii=False), encoding='utf-8')
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = main([str(input_path), '--text'])
            self.assertEqual(code, 0)
            rendered = buffer.getvalue()
            self.assertIn('"decision"', rendered)
            self.assertIn('换版盲试报告', rendered)
            self.assertIn('各班组（含平局班组）', rendered)

    def test_output_file_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / 'round.json'
            output_path = Path(tmp) / 'report.json'
            input_path.write_text(
                json.dumps(_payload(), ensure_ascii=False), encoding='utf-8')
            with redirect_stdout(io.StringIO()):
                code = main([str(input_path), '-o', str(output_path)])
            self.assertEqual(code, 0)
            report = json.loads(output_path.read_text(encoding='utf-8'))
            self.assertEqual(report['totals']['ticket_count'], 2)

    def test_missing_input_returns_error_code(self):
        with redirect_stdout(io.StringIO()):
            code = main(['/nonexistent/round.json'])
        self.assertEqual(code, 2)

    def test_render_text_covers_randomization_and_errors(self):
        from tidefurnace_search.switchreport import run_switch_report
        report = run_switch_report(_payload())
        text = render_text(report)
        self.assertIn('合法分配总数 2', text)
        self.assertIn('双侧概率', text)

        broken = make_payload(
            [('A1', None, [
                ('C0', 'new', [('T0', 2, 'K6', 'crew', 'q')]),
                ('C1', 'new', [('T1', 2, 'K6', 'crew', 'q')]),
                ('C2', 'old', [('T2', 2, 'K6', 'crew', 'q')])])], [])
        broken_report = run_switch_report(broken)
        broken_text = render_text(broken_report)
        self.assertIn('本轮无可换版结论', broken_text)
        self.assertIn('quota_invalid', broken_text)

    def test_empty_round_has_no_comparison_space(self):
        from tidefurnace_search.switchreport import run_switch_report
        report = run_switch_report(
            {'round_id': 'empty', 'areas': [], 'results': []})
        self.assertEqual(report['decision'], 'inconclusive')
        self.assertIsNone(report['randomization']['two_sided_p'])
        self.assertEqual(report['randomization']['legal_allocation_total'], 0)


if __name__ == '__main__':
    unittest.main()
