import json
import sys
from dataclasses import asdict
from tidefurnace_search import Notice, build_index, evaluate, search
from datetime import date
from tidefurnace_search import Asset, BulletinArchive, BulletinRevision, Firmware


def sample_index():
    return build_index([
        Notice('TF-16', '阀 assembly pressure', '检查阀座后测量 pressure seal，再调节。', frozenset({'K6'})),
        Notice('TF-42', 'Motor vibration check', '停机后检查 drive motor。', frozenset({'K6'})),
        Notice('TF-93', '阀 pressure seal', '高压工序 pressure seal 需主管确认。', frozenset({'K6'}), 'lead'),
        Notice('TF-26', 'Pressure seal alignment', 'pressure seal 应避开侧载。', frozenset({'J1'})),
    ])


def ticket_archive():
    families = frozenset({'K6'})
    installed = Firmware(3, 2, 0)
    january = date(2026, 1, 1)
    july = date(2026, 7, 1)
    bulletin_v1 = Notice('SB-48-1', 'Seal pressure test', 'Run the pressure seal test at 120 kPa.', families)
    bulletin_v2 = Notice('SB-48-2', 'Seal pressure relief', 'Isolate the pressure seal circuit before opening.', families, 'lead')
    recalled = Notice('SB-32-1', 'Seal pressure leak', 'Replace the pressure seal from lot 801.', families)
    service = Notice('SB-69-1', 'Seal pressure inspection', 'Check the pressure seal sensor connector.', families)
    archive = BulletinArchive((
        BulletinRevision('SB-48', 1, bulletin_v1, january, (100, 500), Firmware(2, 0, 0)),
        BulletinRevision('SB-48', 2, bulletin_v2, july, (150, 500), installed),
        BulletinRevision('SB-32', 1, recalled, january, (100, 500), installed, withdrawn=july),
        BulletinRevision('SB-69', 1, service, january, (100, 175), installed),
    ))
    return archive, Asset('K6', 155, installed)


def ticket_demo():
    archive, asset = ticket_archive()
    day = date(2026, 7, 1)
    cue = '"pressure seal"'
    views = {}
    for role in ('crew', 'lead'):
        items = archive.find_for_ticket(cue, asset, day, role=role)
        views[role] = [{**asdict(item), 'effective': item.effective.isoformat()} for item in items]
    return views


def run(case):
    if case == 'ticket':
        return ticket_demo()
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
