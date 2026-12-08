"""查询时可见语料的对照验证。

运行：python3 -I /workspace/verification/verify_scopes.py

要点：
1. 以仅含当次查询可见通告的独立索引为对照，检查融合前两路召回的分数、
   名次、最终排序与原文高亮逐项一致，分数绝对误差 <= 1e-9。
2. 对照语料必含：一条不可见长正文、一个只在不可见通告里高频出现的查询词、
   一条可见但未命中查询的通告（仍属于该次评分语料）。
3. 同一查询交替班组/主管，评估分母只含本身份可见且已判相关的通告。
4. 工单场景中撤回修订与主管专用修订不得让班组回退到被取代旧版。
5. 同一索引上交替机型/身份，首查与切换均不重新读取或切分通告正文。
6. 并列分数按稳定通告标识可复核。
"""

import sys
from datetime import date

sys.path.insert(0, '/workspace')

from tidefurnace_search import (
    Asset,
    BulletinArchive,
    BulletinRevision,
    Firmware,
    Notice,
    build_index,
    evaluate,
    scoped_view,
    search,
)
from tidefurnace_search.aliases import expand
from tidefurnace_search.candidates import collect
from tidefurnace_search.char_recall import recall
from tidefurnace_search.field_scores import field_scores
from tidefurnace_search.fusion import fuse
from tidefurnace_search.phrase import contains_all
from tidefurnace_search.query import parse
from tidefurnace_search.rank_order import descending, ranks
from tidefurnace_search.coverage import ratio

TOL = 1e-9
failures = []


def check(condition, label):
    status = 'PASS' if condition else 'FAIL'
    print(f'[{status}] {label}')
    if not condition:
        failures.append(label)


def nearly_equal(left, right):
    if left == right:
        return True
    return abs(left - right) <= TOL


# --- 构造含不可见长正文的合并索引 -----------------------------------------

hidden_long_text = ('turbo seal ' * 60).strip() + '。涡轮密封需要主管专用工装并复测。'
notices = [
    Notice('V-1', 'Pump seal service', 'Replace the pump seal after the pressure check.',
           frozenset({'K6', 'J1'})),
    Notice('V-2', 'Valve seal repair', 'Inspect the valve seal and torque the bolts in order.',
           frozenset({'K6'})),
    Notice('V-3', 'Gearbox oil change', 'Drain and refill the gearbox oil at every major visit.',
           frozenset({'K6'})),  # 可见但不命中 seal
    Notice('L-1', 'Turbo seal bulletin', hidden_long_text,
           frozenset({'K6'}), 'lead'),  # 不可见（班组）长正文，turbo 只在这里高频
    Notice('J-1', 'J1 seal routing', 'Route the J1 seal hose away from the exhaust.',
           frozenset({'J1'})),  # 同权限但机型不同，K6 查询不可见
]
master = build_index(notices)
check(len(hidden_long_text) > max(len(n.text) for n in notices if n.key != 'L-1'),
      '对照语料含一条不可见的长正文通告')
check(
    all('turbo' not in n.text.lower() for n in notices if n.key != 'L-1')
    and hidden_long_text.lower().count('turbo') >= 30,
    'turbo 是只在不可见通告里高频出现的查询词',
)


# --- 对照：独立的仅含可见通告索引 ------------------------------------------

def pre_fusion(index, text, model, role, aliases=None):
    query = parse(text)
    terms = expand(query.terms, aliases or {})
    lexical, coverage = {}, {}
    for key in collect(index, terms, model, role):
        if contains_all(index, key, query.phrases):
            scores = field_scores(index, key, terms)
            coverage[key] = ratio(query.terms, (rows[key] for rows in index.rows.values()))
            lexical[key] = (2 * scores['title'] + scores['text']) * (0.7 + 0.3 * coverage[key])
    chars = {key: value for key, value in recall(index, text, model, role).items()
             if contains_all(index, key, query.phrases)}
    return {
        'lexical_scores': lexical,
        'lexical_order': descending(lexical),
        'lexical_ranks': ranks(descending(lexical)),
        'char_scores': chars,
        'char_order': descending(chars),
        'char_ranks': ranks(descending(chars)),
        'fused': fuse(descending(lexical), descending(chars)),
        'fused_order': descending(fuse(descending(lexical), descending(chars))),
        'coverage': coverage,
    }


def compare_paths(label, text, model, role, aliases=None, limit=8):
    view = scoped_view(master, model, role)
    visible = [master.notices[key] for key in view.notices]
    control = build_index(visible)  # 独立索引，仅含该次查询可见通告
    check(set(control.notices) == set(view.notices), f'{label}: 对照索引只含可见通告')
    if role == 'crew' and model == 'K6':
        query_terms = set(parse(text).terms)
        check('V-3' in view.notices and 'V-3' not in
              {k for k in view.notices
               if query_terms & {token.term
                                 for row in view.rows.values()
                                 for token in row[k]}},
              f'{label}: 可见但未命中查询的通告仍在评分语料中')
    left, right = pre_fusion(view, text, model, role, aliases), pre_fusion(control, text, model, role, aliases)
    same_lex_order = left['lexical_order'] == right['lexical_order']
    same_char_order = left['char_order'] == right['char_order']
    same_fused_order = left['fused_order'] == right['fused_order']
    same_lex_scores = (set(left['lexical_scores']) == set(right['lexical_scores'])
                       and all(nearly_equal(left['lexical_scores'][k], right['lexical_scores'][k])
                               for k in left['lexical_scores']))
    same_char_scores = (set(left['char_scores']) == set(right['char_scores'])
                        and all(nearly_equal(left['char_scores'][k], right['char_scores'][k])
                                for k in left['char_scores']))
    same_fused = (set(left['fused']) == set(right['fused'])
                  and all(nearly_equal(left['fused'][k], right['fused'][k]) for k in left['fused']))
    same_lex_ranks = left['lexical_ranks'] == right['lexical_ranks']
    same_char_ranks = left['char_ranks'] == right['char_ranks']
    check(same_lex_scores, f'{label}: 融合前词项召回分数一致（误差<=1e-9）')
    check(same_lex_ranks, f'{label}: 融合前词项召回名次一致')
    check(same_lex_order, f'{label}: 词项召回排序一致')
    check(same_char_scores, f'{label}: 融合前字符召回分数一致（误差<=1e-9）')
    check(same_char_ranks, f'{label}: 融合前字符召回名次一致')
    check(same_char_order, f'{label}: 字符召回排序一致')
    check(same_fused, f'{label}: 融合后分数一致（误差<=1e-9）')
    check(same_fused_order, f'{label}: 最终排序一致')
    hits_a = search(master, text, model=model, role=role, aliases=aliases, limit=limit)
    hits_b = search(control, text, model=model, role=role, aliases=aliases, limit=limit)
    check(tuple(h.key for h in hits_a) == tuple(h.key for h in hits_b), f'{label}: 最终命中序列一致')
    check(all(nearly_equal(a.score, b.score) for a, b in zip(hits_a, hits_b)),
          f'{label}: 最终命中分数一致（误差<=1e-9）')
    check(all(a.excerpt.text == b.excerpt.text
              and a.excerpt.offset == b.excerpt.offset
              and a.excerpt.highlights == b.excerpt.highlights
              and a.coverage == b.coverage for a, b in zip(hits_a, hits_b)),
          f'{label}: 摘要文本、相对偏移与原文高亮一致')
    return hits_a, left, right


crew_hits, crew_pre, _ = compare_paths('班组 K6 / seal', 'seal', 'K6', 'crew')
check(tuple(h.key for h in crew_hits)[:2] == ('V-1', 'V-2'),
      '班组可搜到的通告集合不因合并索引改变（V-1/V-2 命中，V-3 不命中）')
check('L-1' not in {h.key for h in crew_hits} and 'J-1' not in {h.key for h in crew_hits},
      '主管专用与其他机型通告对班组不可见')
check('V-3' in scoped_view(master, 'K6', 'crew').notices,
      '可见但未命中查询的 V-3 仍属于该次评分语料')

crew_turbo = search(master, 'turbo', model='K6', role='lead')
check('L-1' in {h.key for h in crew_turbo}, '主管可见含高频 turbo 的长正文通告')
check(search(master, 'turbo', model='K6', role='crew') == (),
      'turbo 只在不可见通告高频时班组零召回')

lead_hits, _, _ = compare_paths('主管 K6 / seal', 'seal', 'K6', 'lead')
check(set(h.key for h in lead_hits) == {'V-1', 'V-2', 'L-1'}, '主管语料额外含主管专用长正文')
compare_paths('机型 J1 / seal', 'seal', 'J1', 'crew')


# --- 隐藏语料确实会影响全量统计，而视图结果与全量统计不同 -------------------

view = scoped_view(master, 'K6', 'crew')
full_term = field_scores(master, 'V-1', expand(parse('seal').terms, {}))
view_term = field_scores(view, 'V-1', expand(parse('seal').terms, {}))
check(abs(full_term['text'] - view_term['text']) > TOL,
      '修复前的全量语料分数与可见语料分数确实不同（污染可观测）')
check(nearly_equal(field_scores(build_index([master.notices[k] for k in view.notices]),
                                'V-1', expand(parse('seal').terms, {}))['text'],
                   view_term['text']),
      '视图分数等于独立可见索引分数')


# --- 交替身份的评估分母 ----------------------------------------------------

qrels = {'V-1': 3, 'V-2': 2, 'L-1': 3, 'V-3': 0}
report_crew = evaluate(master, [('seal', 'K6', 'crew', qrels)], depth=5)
report_lead = evaluate(master, [('seal', 'K6', 'lead', qrels)], depth=5)
# 班组可见且相关的只有 V-1、V-2，两个都在深度内 -> 召回 1.0；
# 若把不可见的 L-1 计入分母则只有 2/3。
check(nearly_equal(report_crew['queries'][0]['recall'], 1.0),
      '班组评估召回分母只含本身份可见且相关的通告')
# 主管可见且相关的为 V-1、V-2、L-1，深度 2 时只能看到其中两个 -> 2/3。
report_lead_d2 = evaluate(master, [('seal', 'K6', 'lead', qrels)], depth=2)
check(nearly_equal(report_lead_d2['queries'][0]['recall'], 2 / 3),
      '主管评估按原深度评估，分母含本身份全部可见相关通告')
# 主管实际序 V-1、L-1、V-2；让 V-2 为唯一 3 级而前两位为 2 级，
# 深度 2 漏掉 3 级文档，nDCG 严格小于 1，且理想序列只由可见判断构成。
qrels_ndcg = {'V-1': 2, 'V-2': 3, 'L-1': 2, 'V-3': 0}
report_lead_ndcg = evaluate(master, [('seal', 'K6', 'lead', qrels_ndcg)], depth=2)
check(0.0 < report_lead_ndcg['queries'][0]['ndcg'] < 1.0,
      '主管深度截断时 nDCG 按可见判断的理想序列归一')
# 班组视图不含 L-1，同一判断集的理想序列也随之改变，证明评估语料已按身份隔离。
report_crew_ndcg = evaluate(master, [('seal', 'K6', 'crew', qrels_ndcg)], depth=2)
check(report_crew_ndcg['queries'][0]['ndcg'] != report_lead_ndcg['queries'][0]['ndcg'],
      '班组与主管的 nDCG 基于各自可见语料独立归一')
# 交替执行结果稳定可复核。
again_crew = evaluate(master, [('seal', 'K6', 'crew', qrels)], depth=5)
again_lead = evaluate(master, [('seal', 'K6', 'lead', qrels)], depth=5)
check(again_crew == report_crew and again_lead == report_lead, '班组/主管交替评估结果可复核')


# --- 工单：撤回修订与主管专用修订不得回退旧版 ------------------------------

families = frozenset({'K6'})
fw2 = Firmware(2, 0, 0)
fw3 = Firmware(3, 0, 0)
jan = date(2026, 1, 1)
jul = date(2026, 7, 1)
aug = date(2026, 8, 1)
archive = BulletinArchive((
    BulletinRevision('SB-7', 1,
                     Notice('SB-7-1', 'Seal pressure baseline',
                            'Run the pressure seal baseline procedure.', families),
                     jan, (100, 500), fw2),
    BulletinRevision('SB-7', 2,
                     Notice('SB-7-2', 'Seal pressure lead only',
                            'Lead only pressure seal isolation steps.', families, 'lead'),
                     jul, (100, 500), fw3),
    BulletinRevision('SB-8', 1,
                     Notice('SB-8-1', 'Seal pressure legacy',
                            'Legacy pressure seal note for old firmware.', families),
                     jan, (100, 500), fw2),
    BulletinRevision('SB-8', 2,
                     Notice('SB-8-2', 'Seal pressure withdrawn',
                            'Withdrawn pressure seal revision content.', families),
                     jul, (100, 500), fw3, withdrawn=aug),
))
new_asset = Asset('K6', 200, fw3)
old_asset = Asset('K6', 200, fw2)
on = date(2026, 9, 1)
crew_new = archive.find_for_ticket('"pressure seal"', new_asset, on, role='crew')
lead_new = archive.find_for_ticket('"pressure seal"', new_asset, on, role='lead')
crew_old = archive.find_for_ticket('"pressure seal"', old_asset, on, role='crew')
crew_keys = {(e.series, e.revision) for e in crew_new}
lead_keys = {(e.series, e.revision) for e in lead_new}
old_keys = {(e.series, e.revision) for e in crew_old}
check(('SB-7', 1) not in crew_keys and ('SB-7', 2) not in crew_keys,
      '主管专用现行修订阻止班组回退到被取代的 SB-7 旧版')
check(('SB-8', 1) not in crew_keys and ('SB-8', 2) not in crew_keys,
      '撤回的现行修订阻止班组回退到被取代的 SB-8 旧版')
check(('SB-7', 2) in lead_keys and ('SB-8', 2) not in lead_keys,
      '主管可看到主管专用修订；撤回修订对主管同样不可见')
check(old_keys == {('SB-7', 1), ('SB-8', 1)},
      '未达到新修订固件要求的旧设备仍由旧版服务')


# --- 交替查询不重新读取或切分正文 ------------------------------------------

import tidefurnace_search.index as index_mod
import tidefurnace_search.char_recall as char_mod
import tidefurnace_search.search as search_mod

real_tokenize = index_mod.tokenize
real_shingles = char_mod.shingles
tokenized_inputs = []
shingled_inputs = []


def counting_tokenize(text):
    tokenized_inputs.append(text)
    return real_tokenize(text)


def counting_shingles(text, *args, **kwargs):
    shingled_inputs.append(text)
    return real_shingles(text, *args, **kwargs)


index_mod.tokenize = counting_tokenize
# search 模块从 aliases 等导入；char_recall 在模块内引用 shingles。
char_mod.shingles = counting_shingles
try:
    fresh = build_index(notices)
    baseline_token_calls = len(tokenized_inputs)
    baseline_shingle_calls = len(shingled_inputs)
    sequence = [
        ('seal', 'K6', 'crew'), ('seal', 'K6', 'lead'),
        ('seal', 'J1', 'crew'), ('turbo', 'K6', 'lead'),
        ('seal', 'K6', 'crew'), ('seal', 'J1', 'lead'),
        ('valve', 'K6', 'crew'), ('seal', 'K6', 'lead'),
    ]
    for text, model, role in sequence:
        search(fresh, text, model=model, role=role)
    doc_token_calls = [arg for arg in tokenized_inputs[baseline_token_calls:]
                       if any(isinstance(arg, str) and arg == getattr(n, f)
                              for n in notices for f in ('title', 'text'))]
    doc_shingle_calls = [arg for arg in shingled_inputs[baseline_shingle_calls:]
                         if any(isinstance(arg, str) and arg == n.title for n in notices)]
    check(not doc_token_calls, '首查与切换机型/身份均不重新切分任何通告正文/标题')
    check(not doc_shingle_calls, '字符召回不重新生成通告标题三元组')
finally:
    index_mod.tokenize = real_tokenize
    char_mod.shingles = real_shingles

# 视图缓存：同条件返回同一对象，切换条件不触碰正文。
first = scoped_view(master, 'K6', 'crew')
second = scoped_view(master, 'K6', 'crew')
check(first is second, '相同机型/身份复用缓存视图')
j1 = scoped_view(master, 'J1', 'crew')
lead_k6 = scoped_view(master, 'K6', 'lead')
check(j1 is not first and lead_k6 is not first, '切换条件生成各自独立视图')
check(all(first.rows[f][k] is master.rows[f][k] for f in first.rows for k in first.notices),
      '视图复用主索引词项元组（零重新切分）')
check(all(first.inverted[f][t][k] is master.inverted[f][t][k]
          for f in first.inverted for t in first.inverted[f] for k in first.inverted[f][t]),
      '视图复用主索引位置表')
check(all(first.title_shingles[k] is master.title_shingles[k] for k in first.notices),
      '视图复用主索引标题三元组')
check(scoped_view(master, None, 'lead') is master, '全量可见时直接使用主索引，不复制语料')


# --- 并列分数可复核 --------------------------------------------------------

tie_notices = [
    Notice('T-1', 'seal alpha', 'seal', frozenset({'K6'})),
    Notice('T-2', 'seal beta', 'seal', frozenset({'K6'})),
    Notice('T-3', 'seal gamma', 'seal', frozenset({'K6'})),
]
tie_index = build_index(tie_notices)
tie_orders = {tuple(h.key for h in search(tie_index, 'seal', model='K6', role=r))
              for r in ('crew', 'lead') for _ in range(3)}
check(len(tie_orders) == 1, '并列分数按稳定通告标识排序且重复运行一致')


# --- 边界行为保持 ----------------------------------------------------------

check(search(master, '', model='K6', role='crew') == (), '空白查询返回空序列')
try:
    search(master, 'seal', role='admin')
    check(False, '非法角色触发 ValueError')
except ValueError:
    check(True, '非法角色触发 ValueError')
try:
    evaluate(master, [], depth=5)
    check(False, '空评估用例触发 ValueError')
except ValueError:
    check(True, '空评估用例触发 ValueError')

print()
if failures:
    print(f'{len(failures)} 项检查失败：')
    for item in failures:
        print(' -', item)
    sys.exit(1)
print('全部检查通过。')
