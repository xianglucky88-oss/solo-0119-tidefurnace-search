# 潮炉检索

供设备维修工程师检索离线故障通告。接受带机型与权限字段的通告，返回受约束的混合排序、原文命中位置和相关性度量。

需要 Python 3.11 或更新版本。运行时只使用标准库。样例使用确定性的本地合成输入。

```bash
python3 -m compileall -q tidefurnace_search examples
```

在仓库根目录运行样例，程序将结果以 JSON 写到标准输出。

| 操作 | 命令 | 可观察结果 |
|---|---|---|
| 通告索引与混合召回 | `python3 -m examples.demo search` | 返回受当前角色及机型过滤的通告排行 |
| 短语证据定位 | `python3 -m examples.demo evidence` | 返回短语命中的原文及相对坐标 |
| 相关性离线评估 | `python3 -m examples.demo report` | 返回逐查询和宏平均的排序质量 |
| 按维修工单查询有效通告 | `python3 -m examples.demo ticket` | 按指定日期、设备序列号和固件筛选有效修订，再给可见结果附上修订号与原文证据。 |

## Python 调用

```python
from tidefurnace_search import Notice, build_index, search

index = build_index([
    Notice('TF-16', 'Valve seal', 'Measure the pressure seal before startup.', frozenset({'K6'})),
])
for hit in search(index, '"pressure seal"', model='K6'):
    print(hit.key, hit.title, hit.excerpt.text, hit.excerpt.highlights)
```

- 通告提供唯一编号、标题、正文、适用机型集合及访问级别。`crew` 可以读取普通通告，`lead` 可以读取普通及主管通告。调用方负责从自己的认证结果传入角色。
- 引号内的短语要求在单一字段中连续命中。摘要内的高亮使用 Python 字符下标，起点包含、终点排除。`excerpt.offset` 是摘要起点在原正文中的字符下标。
- `evaluate` 接收 `(查询, 机型, 角色, {通告编号: 0–3 级判断})` 元组序列，返回逐查询及宏平均的 nDCG、召回率、MRR 和已判断比例。词项检索和字片段检索独立排名，再用名次融合。

## 按维修工单查询有效通告

序列号两端均包含；固件上限与撤回日期均为排除边界。同一通告系列的最高适用修订在访问过滤之前确定。若该修订撤回或仅主管可见，普通工单不会回退到已被替代的旧指令。旧版仍可服务于未达到新修订固件要求的设备。

## 换版盲试报告

`tidefurnace_search/switchreport` 处理同一轮盲试：按工单编号核对两版排名与共同审阅等级，逐条报告指定深度内是否找到等级至少为 2 的通告及净改善/净退步/平局，保留平局班组，并给出各班组、各试验区与全轮“改善工单数比退步工单数多多少”。随机化对照范围是满足各试验区展示顺序配额的全部等可能分配，双侧概率、极端分配数与合法分配总数均由整数动态规划精确计算（含绝对值恰好相等的分配）。打乱交付顺序、重发相同记录或拆单交付不改变归属与结论；交换新旧版身份时改善与退步互换、双侧概率不变。

```bash
python3 -I -c "import runpy, sys; sys.path.insert(0, '.'); \
  sys.argv=['cli','switchreport_data/blind_round_example.json','--text']; \
  runpy.run_module('tidefurnace_search.switchreport.cli', run_name='__main__')"
```

输入示例位于 `switchreport_data/`（含一轮正常盲试与一轮带登记/数据错误的盲试），方法说明见 `tidefurnace_search/switchreport/README.md`。

基线使用生产入口验证，自动化测试套件延后维护。
