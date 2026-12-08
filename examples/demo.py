import json
import sys
from dataclasses import asdict
from tidefurnace_search import Notice, build_index, evaluate, search
from datetime import date
from tidefurnace_search import Asset, BulletinArchive, BulletinRevision, Firmware
from tidefurnace_search import DeliveryReceiver
from tidefurnace_search.delivery import BATCH_LIMIT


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


DELIVERY_NS = 'urn:tidefurnace:delivery:1'


def delivery_document():
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<d:delivery xmlns:d="{DELIVERY_NS}">
  <d:batch number="B-2026-01" model="K6">
    <d:revision>
      <d:series>SB-48</d:series>
      <d:number>1</d:number>
      <d:key>SB-48-1</d:key>
      <d:title>Seal pressure test</d:title>
      <d:body>Run the pressure seal test at 120 kPa, 检查阀座。</d:body>
      <d:effective>2026-01-01</d:effective>
      <d:serials first="100" last="500"/>
      <d:firmware introduced="2.0.0"/>
    </d:revision>
  </d:batch>
  <d:batch number="B-2026-02" model="K6">
    <d:revision>
      <d:series>SB-48</d:series>
      <d:number>2</d:number>
      <d:key>SB-48-2</d:key>
      <d:title>Seal pressure relief</d:title>
      <d:body><![CDATA[Isolate the pressure seal circuit & vent before opening.]]></d:body>
      <d:access>lead</d:access>
      <d:effective>2026-07-01</d:effective>
      <d:serials first="150" last="500"/>
      <d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
  <d:batch number="B-2026-03" model="K6">
    <d:revision>
      <d:series>SB-32</d:series>
      <d:number>1</d:number>
      <d:key>SB-32-1</d:key>
      <d:title>Seal pressure leak</d:title>
      <d:body>Replace the pressure seal from lot 801.</d:body>
      <d:effective>2026-01-01</d:effective>
      <d:serials first="100" last="500"/>
      <d:firmware introduced="3.2.0"/>
    </d:revision>
    <d:revision>
      <d:series>SB-32</d:series>
      <d:number>1</d:number>
      <d:key>SB-32-1B</d:key>
      <d:title>Seal pressure leak</d:title>
      <d:body>Replace the pressure seal from lot 802.</d:body>
      <d:effective>2026-01-01</d:effective>
      <d:serials first="100" last="500"/>
      <d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
  <d:batch number="B-2026-04" model="K6">
    <d:revision>
      <d:series>SB-69</d:series>
      <d:number>1</d:number>
      <d:key>SB-69-1</d:key>
      <d:title>Seal pressure inspection</d:title>
      <d:body>Check the pressure seal sensor connector &amp; harness&#x3002;</d:body>
      <d:effective>2026-01-01</d:effective>
      <d:serials first="100" last="175"/>
      <d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
</d:delivery>
'''.encode('utf-8')


def rejection_document():
    return f'''<d:delivery xmlns:d="{DELIVERY_NS}">
  <d:batch number="C-1" model="K6">
    <d:revision>
      <d:series>SB-77</d:series><d:number>1</d:number><d:key>SB-77-1</d:key>
      <d:title>Seal pressure sensor</d:title><d:body>Inspect the pressure seal sensor.</d:body>
      <d:effective>2026-01-01</d:effective><d:serials first="100" last="500"/><d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
  <d:batch number="C-2" model="K6">
    <d:revision>
      <d:series>SB-78</d:series><d:number>1</d:number><d:key>SB-77-1</d:key>
      <d:title>Seal pressure gauge</d:title><d:body>Calibrate the pressure seal gauge.</d:body>
      <d:effective>2026-01-01</d:effective><d:serials first="100" last="500"/><d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
  <d:batch number="C-3" model="K6">
    <d:revision>
      <d:series>SB-79</d:series><d:number>1</d:number><d:key>SB-79-1</d:key>
      <d:title>Seal pressure valve</d:title><d:body>Adjust the pressure seal valve.</d:body>
      <d:effective>2026-01-01</d:effective><d:serials first="500" last="100"/><d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
  <d:batch number="C-4" model="K6">
    <d:revision>
      <d:series>SB-80</d:series><d:number>1</d:number><d:key>SB-80-1</d:key>
      <d:title>Seal pressure pump</d:title><d:body>Service the pressure seal pump.</d:body>
      <d:effective>2026-01-01</d:effective><d:serials first="100" last="500"/><d:firmware introduced="3.2.0"/>
    </d:revision>
  </d:batch>
</d:delivery>
'''.encode('utf-8')


def batch_xml(number, series, revision, key, body):
    return (f'<d:batch number="{number}" model="K6"><d:revision>'
            f'<d:series>{series}</d:series><d:number>{revision}</d:number>'
            f'<d:key>{key}</d:key><d:title>Seal pressure note</d:title>'
            f'<d:body>{body}</d:body><d:effective>2026-01-01</d:effective>'
            f'<d:serials first="100" last="500"/><d:firmware introduced="3.2.0"/>'
            f'</d:revision></d:batch>').encode('utf-8')


def delivery_head():
    return f'<?xml version="1.0"?><d:delivery xmlns:d="{DELIVERY_NS}">'.encode('utf-8')


def tricky_chunks(document):
    points = []
    for marker, extra in (('检'.encode('utf-8'), 1), (b'&#x3002;', 3), (b'&amp;', 2),
                          (b']]>', 1), (b']]>', 2), (b'<![CDATA[', 5),
                          (b'<d:batch', 2), (b'<d:delivery', 2)):
        at = document.find(marker)
        assert at >= 0, marker
        points.append(at + extra)
    chunks, start = [], 0
    for point in sorted(set(points)):
        chunks.append(document[start:point])
        start = point
    chunks.append(document[start:])
    return [chunk for chunk in chunks if chunk]


def run_delivery(chunks):
    receiver = DeliveryReceiver()
    collected = []
    for chunk in chunks:
        collected.extend(receiver.feed(chunk))
    receiver.close()
    assert tuple(collected) == receiver.receipts
    return receiver


def receipt_view(receipt):
    view = {'number': receipt.number, 'status': receipt.status}
    if receipt.category is not None:
        view['category'] = receipt.category
        view['position'] = receipt.position
    return view


def termination_view(termination):
    if termination is None:
        return None
    return {'category': termination.category, 'position': termination.position}


def ticket_view(items):
    return [{**asdict(item), 'effective': item.effective.isoformat()} for item in items]


def archived_view(receiver, receipt):
    return [[item.series, item.revision, item.notice.key, item.notice.title, item.notice.text]
            for item in receiver.archived_revisions(receipt)]


def expected_revisions():
    families = frozenset({'K6'})
    return (
        BulletinRevision('SB-48', 1, Notice(
            'SB-48-1', 'Seal pressure test',
            'Run the pressure seal test at 120 kPa, 检查阀座。', families),
            date(2026, 1, 1), (100, 500), Firmware(2, 0, 0)),
        BulletinRevision('SB-48', 2, Notice(
            'SB-48-2', 'Seal pressure relief',
            'Isolate the pressure seal circuit & vent before opening.', families, 'lead'),
            date(2026, 7, 1), (150, 500), Firmware(3, 2, 0)),
        BulletinRevision('SB-69', 1, Notice(
            'SB-69-1', 'Seal pressure inspection',
            'Check the pressure seal sensor connector & harness。', families),
            date(2026, 1, 1), (100, 175), Firmware(3, 2, 0)),
    )


def delivery_demo():
    document = delivery_document()
    asset = Asset('K6', 155, Firmware(3, 2, 0))
    cue = '"pressure seal"'
    before_day = date(2026, 6, 1)
    after_day = date(2026, 7, 1)

    # 同一交付按整块、逐字节、多字节字/前缀/字符引用/CDATA 结束符切分送达，结果须一致。
    chunkings = {
        'block': [document],
        'bytewise': [document[i:i + 1] for i in range(len(document))],
        'split': tricky_chunks(document),
    }
    receivers = {name: run_delivery(chunks) for name, chunks in chunkings.items()}

    def fingerprint(receiver):
        last = receiver.receipts[-1]
        return {
            'receipts': [receipt_view(item) for item in receiver.receipts],
            'termination': termination_view(receiver.termination),
            'archived': archived_view(receiver, last),
            'hits': {role: ticket_view(receiver.find_for_ticket(last, cue, asset, before_day, role=role))
                     for role in ('crew', 'lead')},
        }

    fingerprints = {name: fingerprint(receiver) for name, receiver in receivers.items()}
    assert fingerprints['block'] == fingerprints['bytewise'] == fingerprints['split']

    # 等价的前缀写法（换前缀、默认命名空间）给出同样的归档内容。
    alt_prefixed = (document.replace(b'<d:', b'<m:').replace(b'</d:', b'</m:')
                    .replace(b'xmlns:d=', b'xmlns:m='))
    alt_default = (document.replace(b'<d:delivery xmlns:d=', b'<delivery xmlns=')
                   .replace(b'</d:delivery>', b'</delivery>')
                   .replace(b'<d:', b'<').replace(b'</d:', b'</'))
    for variant in (alt_prefixed, alt_default):
        other = run_delivery([variant])
        assert ([(r.number, r.status, r.category) for r in other.receipts]
                == [(r.number, r.status, r.category) for r in receivers['block'].receipts])
        assert archived_view(other, other.receipts[-1]) == fingerprints['block']['archived']

    receiver = receivers['block']
    first, second, third, fourth = receiver.receipts
    assert (first.status, second.status, third.status, fourth.status) == (
        'confirmed', 'confirmed', 'rejected', 'confirmed')
    # 重复修订指向后出现的修订，位置为文档字节位置。
    duplicate_at = document.rfind(b'<d:revision>', 0, document.find(b'<d:key>SB-32-1B</d:key>'))
    assert third.category == 'duplicate-revision' and third.position == duplicate_at

    # 同一工单在新批次启用前后各核对一次。
    before = {role: ticket_view(receiver.find_for_ticket(second, cue, asset, before_day, role=role))
              for role in ('crew', 'lead')}
    after = {role: ticket_view(receiver.find_for_ticket(second, cue, asset, after_day, role=role))
             for role in ('crew', 'lead')}
    assert [item['revision'] for item in before['crew']] == [1]
    assert [item['revision'] for item in after['lead']] == [2]
    # 新生效修订仅主管可见时，普通维修员不能回退到已被替代的旧指令。
    assert after['crew'] == []

    # 交班后凭成功回执复查：可查范围只含截至该回执已确认的批次。
    snapshot_second = ticket_view(receiver.find_for_ticket(second, cue, asset, before_day, role='lead'))
    snapshot_fourth = ticket_view(receiver.find_for_ticket(fourth, cue, asset, before_day, role='lead'))
    assert [item['series'] for item in snapshot_second] == ['SB-48']
    assert [item['series'] for item in snapshot_fourth] == ['SB-69', 'SB-48']

    # 工单查询与把当时已确认的通告直接整理成档案的结果一致。
    direct = BulletinArchive(expected_revisions())
    for day in (before_day, after_day):
        for role in ('crew', 'lead'):
            assert (ticket_view(receiver.find_for_ticket(fourth, cue, asset, day, role=role))
                    == ticket_view(direct.find_for_ticket(cue, asset, day, role=role)))

    # 拒收回执与他人回执都不能作为查询依据。
    def error_of(call):
        try:
            call()
        except ValueError as exc:
            return str(exc)
        raise AssertionError('应当拒绝查询')

    rejected_query = error_of(lambda: receiver.find_for_ticket(third, cue, asset, before_day))
    foreign_query = error_of(lambda: run_delivery([rejection_document()]).find_for_ticket(
        first, cue, asset, before_day))

    # 重复修订、正文撞号、无效适用范围的拒收类别与首个问题字段位置。
    problem_document = rejection_document()
    problem_receiver = run_delivery([problem_document])
    rejections = [receipt_view(item) for item in problem_receiver.receipts]
    collision_at = problem_document.find(b'<d:key>SB-77-1</d:key>', problem_document.find(b'C-2'))
    range_at = problem_document.find(b'<d:serials', problem_document.find(b'C-3'))
    assert rejections[1] == {'number': 'C-2', 'status': 'rejected',
                             'category': 'collision', 'position': collision_at}
    assert rejections[2] == {'number': 'C-3', 'status': 'rejected',
                             'category': 'invalid-range', 'position': range_at}
    assert rejections[0]['status'] == rejections[3]['status'] == 'confirmed'

    # 终止行为：拒收文档类型声明、非 UTF-8 编码、语法错误、截断与两类限额。
    terminations = {}

    doctype_receiver = run_delivery([
        b'<?xml version="1.0"?><!DOCTYPE d:delivery><d:delivery xmlns:d="urn:tidefurnace:delivery:1"/>'])
    terminations['doctype'] = termination_view(doctype_receiver.termination)
    assert terminations['doctype']['category'] == 'doctype'

    latin1_receiver = run_delivery([
        b'<?xml version="1.0" encoding="ISO-8859-1"?><d:delivery xmlns:d="urn:tidefurnace:delivery:1"/>'])
    terminations['encoding'] = termination_view(latin1_receiver.termination)
    assert terminations['encoding'] == {'category': 'encoding', 'position': 0}

    utf16_receiver = run_delivery([
        '<?xml version="1.0"?><d:delivery xmlns:d="urn:tidefurnace:delivery:1"/>'.encode('utf-16')])
    terminations['encoding_utf16'] = termination_view(utf16_receiver.termination)
    assert terminations['encoding_utf16'] == {'category': 'encoding', 'position': 0}

    syntax_receiver = run_delivery([
        b'<d:delivery xmlns:d="urn:tidefurnace:delivery:1"><d:batch number="X" model="K6">'
        b'</d:batch></d:wrong></d:delivery>'])
    terminations['syntax'] = termination_view(syntax_receiver.termination)
    assert terminations['syntax']['category'] == 'syntax'

    protocol_receiver = run_delivery([b'<catalog/>'])
    terminations['protocol'] = termination_view(protocol_receiver.termination)
    assert terminations['protocol'] == {'category': 'protocol', 'position': 0}

    # 连接结束时仍有未闭合内容：截断指向输入结束处，已确认批次继续可查。
    cut = document.find(b'</d:batch>') + len(b'</d:batch>')
    truncated_receiver = run_delivery([document[:cut]])
    terminations['truncated'] = termination_view(truncated_receiver.termination)
    assert terminations['truncated'] == {'category': 'truncated', 'position': cut}
    assert [item.number for item in truncated_receiver.receipts] == ['B-2026-01']
    terminated_queryable = ticket_view(truncated_receiver.find_for_ticket(
        truncated_receiver.receipts[0], cue, asset, before_day))
    assert [item['revision'] for item in terminated_queryable] == [1]

    # 单批超过 64 KiB 原始 XML 即终止，已确认批次保留。
    oversized = (delivery_head() + batch_xml('B-1', 'SB-90', 1, 'SB-90-1', 'ok')
                 + batch_xml('B-2', 'SB-91', 1, 'SB-91-1', 'x' * 70000)
                 + b'</d:delivery>')
    oversized_receiver = run_delivery([oversized])
    terminations['batch_too_large'] = termination_view(oversized_receiver.termination)
    assert terminations['batch_too_large'] == {
        'category': 'batch-too-large',
        'position': oversized.find(b'<d:batch number="B-2"') + BATCH_LIMIT}
    assert [item.number for item in oversized_receiver.receipts] == ['B-1']

    # 待处理输入超过 256 KiB 缓冲预算即终止，已确认批次保留。
    flooded = delivery_head() + batch_xml('B-1', 'SB-90', 1, 'SB-90-1', 'ok') + b' ' * 300000
    flooded_receiver = run_delivery([flooded])
    terminations['buffer_limit'] = termination_view(flooded_receiver.termination)
    assert terminations['buffer_limit'] == {'category': 'buffer-limit', 'position': len(flooded)}
    assert [item.number for item in flooded_receiver.receipts] == ['B-1']
    try:
        flooded_receiver.feed(b' ')
        raise AssertionError('终止后不应再接收输入')
    except ValueError:
        pass

    return {
        'receipts': fingerprints['block']['receipts'],
        'chunking_consistent': True,
        'prefix_equivalent': True,
        'ticket': {'before_effective': before, 'after_effective': after},
        'snapshot': {'B-2026-02': snapshot_second, 'B-2026-04': snapshot_fourth},
        'direct_archive_consistent': True,
        'rejected_receipt_query': rejected_query,
        'foreign_receipt_query': foreign_query,
        'rejections': rejections,
        'terminations': terminations,
        'terminated_queryable': terminated_queryable,
    }


def run(case):
    if case == 'ticket':
        return ticket_demo()
    if case == 'delivery':
        return delivery_demo()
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
