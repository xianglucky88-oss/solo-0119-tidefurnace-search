# 换版盲试报告（switchreport）

同一轮盲试的换版报告模块。班组对同一批工单盲评新旧两版排序，班组内所有
工单沿用同一展示顺序；每个试验区一半班组先看新版、另一半先看旧版。模块只
依赖 Python 标准库。

## 输入

单个 JSON 对象，包含：

- `round_id`：轮次标识（可选）。
- `default_depth`：工单未单独给 `depth` 时使用的指定深度（可选）。
- `thresholds.min_net_improvement`：试验约定的净改善正数下限（正整数）。
- `thresholds.two_sided_p`：双侧概率阈值，取 (0, 1]。
- `areas[]`：试验区登记。
  - `area_id`、可选 `new_first_quota`（缺省时要求班组数为偶数并取一半）。
  - `crews[]`：`crew_id`、`first_version`（`new`/`old`，兼容“新版/旧版”）、
    `tickets[]`（`ticket_id`、`depth` 及 `text`/`model`/`role` 留档字段）。
- `results[]`：离线结果记录，含 `ticket_id`、`version`、`ranking[]`
  （每项 `notice_id`、从 1 开始连续的 `rank`、审阅等级 `grade`；
  `null` 表示未审阅）、可选 `score` 与 `delivery`。

试验名单、工单的班组归属和班组实际展示顺序一律以登记为准。打乱交付顺序、
重发完全相同的记录，或把同班组工单拆在多份交付中，都不改变报告。

## 逐工单判定

按工单编号核对两版排名与共同审阅等级；同文不同机型或角色的工单编号不同，
仍是各自独立的试验记录。对每条工单报告两版在指定深度内能否找到等级至少为
2 的通告，并给出：

- `improved` 净改善：仅新版命中；
- `regressed` 净退步：仅旧版命中；
- `tie` 平局：两版同时命中或同时未命中。

## 精确随机化推断

令班组 b 的 d_b 为实测顺序下“先看位置命中数减后看位置命中数”的班组内合计。
原假设（换版无效、仅展示位置有影响）下，翻转班组 b 的展示顺序把其贡献由
d_b 变为 -d_b。对照范围是满足各试验区新版先看配额的全部等可能分配，总数为
各区组合数之积；轮次净改善分布用整数子集和动态规划精确计数，不做近似。

双侧概率 = 满足 |净改善| ≥ |实测净改善| 的分配数 / 合法分配总数，
绝对值恰好相等的分配同样计入。报告同时给出确切的极端分配数、合法分配总数、
约分分数与浮点值，以及完整的净改善取值分布。

只有观测净改善达到约定正数下限且双侧概率不高于约定阈值时，报告才给出
`switch_allowed`；否则为 `switch_rejected`。出现登记冲突、工单缺少一侧结果、
任一版指定深度内有未审阅通告、共同等级冲突或展示顺序不符合配额时，结论为
`inconclusive`，并在 `errors` 中逐条列出对应工单或试验区及原因。

交换全轮新旧版身份时，改善与退步互换、观测净改善变号，双侧概率保持不变
（`swap_versions` 可用于复核）。

## 用法

```bash
PYTHONPATH 不可与 -I 同时生效；隔离模式下可用：
python3 -I -c "import runpy, sys; sys.path.insert(0, '.'); \
  sys.argv=['cli','data.json','--text']; \
  runpy.run_module('tidefurnace_search.switchreport.cli', run_name='__main__')"
```

```python
from tidefurnace_search.switchreport import run_switch_report
report = run_switch_report(payload)
report['decision']            # switch_allowed / switch_rejected / inconclusive
report['randomization']       # 精确双侧概率、极端分配数、合法分配总数、分布
```
