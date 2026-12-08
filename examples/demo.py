import json
import sys
from dataclasses import asdict
from tidefurnace_search import Notice, build_index, evaluate, search


def sample_index():
    return build_index([
        Notice('TF-16', '阀 assembly pressure', '检查阀座后测量 pressure seal，再调节。', frozenset({'K6'})),
        Notice('TF-42', 'Motor vibration check', '停机后检查 drive motor。', frozenset({'K6'})),
        Notice('TF-93', '阀 pressure seal', '高压工序 pressure seal 需主管确认。', frozenset({'K6'}), 'lead'),
        Notice('TF-26', 'Pressure seal alignment', 'pressure seal 应避开侧载。', frozenset({'J1'})),
    ])


def run(case):
    index = sample_index()
    if case == 'search':
        hits = search(index, 'pressur 阀', model='K6', aliases={'pressur': ('pressure',)})
        return [asdict(hit) for hit in hits]
    if case == 'evidence':
        hits = search(index, '"pressure seal"', model='K6')
        return [asdict(hit) for hit in hits]
    if case == 'report':
        return evaluate(index, [('pressure', 'K6', 'crew', {'TF-16': 3}),
                               ('drive motor', 'K6', 'crew', {'TF-42': 3})])
    raise ValueError(f'未知演示 {case}')


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1]), ensure_ascii=False, indent=2))
