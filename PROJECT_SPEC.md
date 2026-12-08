# 潮炉检索产品规格

供设备维修工程师检索离线故障通告。接受带机型与权限字段的通告，返回受约束的混合排序、原文命中位置和相关性度量。

**领域** AI/ML · 搜索与推荐

维修工程师从工业设备故障通告找到可操作的维修依据。分词与别名→倒排索引与 BM25→约束融合排序→离线相关性评估。

## 生产工作流

### 通告索引与混合召回

`python3 -m examples.demo search`

- 流程为 解析查询 → 应用机型和角色 → 融合词项和字符候选 → 组装结果。
- 成功时返回受当前角色及机型过滤的通告排行。
- 边界或失败表现为空白查询返回空序列；非法角色触发 ValueError。

### 短语证据定位

`python3 -m examples.demo evidence`

- 流程为 识别短语 → 验证位置 → 合并范围 → 切出可复核片段。
- 成功时返回短语命中的原文及相对坐标。
- 边界或失败表现为所有字段都没有完整短语时没有结果。

### 相关性离线评估

`python3 -m examples.demo report`

- 流程为 运行查询 → 读取判断 → 计算四个指标 → 汇总宏平均。
- 成功时返回逐查询和宏平均的排序质量。
- 边界或失败表现为空判断集或错误等级引发 ValueError。

### 按维修工单查询有效通告

`python3 -m examples.demo ticket`

- 工作流依次执行按工单时点和资产筛出适用修订 → 先确定有效修订和撤回状态，再检查角色 → 建立可见语料索引并返回维修证据。
- 返回设备当前可见的有效通告、版本和原文证据。
- 限制访问或撤回的现行通告阻止回退到同系列旧指令。

## 职责与接口

| 模块 | 职责 |
|---|---|
| `tidefurnace_search/normalization.py` | 统一 Unicode 词形并保留原文字符偏移 |
| `tidefurnace_search/tokens.py` | 将设备编号、拉丁词和单个汉字变为有位置的词项 |
| `tidefurnace_search/documents.py` | 校验维修通告记录及权限维度 |
| `tidefurnace_search/aliases.py` | 为查询追加有折扣的替代词并保留原词权重 |
| `tidefurnace_search/query.py` | 解析带引号短语和普通设备查询 |
| `tidefurnace_search/postings.py` | 构建稀疏倒排表和词项出现位置 |
| `tidefurnace_search/corpus_stats.py` | 提供倒排排名的长度归一化与逆文档频率 |
| `tidefurnace_search/index.py` | 装配字段索引与语料长度统计 |
| `tidefurnace_search/eligibility.py` | 按机型与角色筛选可见通告 |
| `tidefurnace_search/candidates.py` | 从字段倒排表取得候选并应用可访问条件 |
| `tidefurnace_search/phrase.py` | 从字段位置表验证词序连续的短语 |
| `tidefurnace_search/bm25.py` | 按字段长度和频率计算经典 BM25 分数 |
| `tidefurnace_search/field_scores.py` | 分别累计标题与正文的 BM25 贡献 |
| `tidefurnace_search/shingles.py` | 构造标题字符三元组供近似检索 |
| `tidefurnace_search/char_recall.py` | 按标题字符片段重叠程度生成近似候选 |
| `tidefurnace_search/coverage.py` | 计算原查询词在多字段中的覆盖率 |
| `tidefurnace_search/rank_order.py` | 以分数和稳定通告标识对候选排序 |
| `tidefurnace_search/fusion.py` | 融合两套召回名次并处理各自缺席的候选 |
| `tidefurnace_search/highlights.py` | 计算短语优先的原文字段匹配范围并合并交叠 |
| `tidefurnace_search/excerpt.py` | 围绕可定位证据截取正文并转换相对偏移 |
| `tidefurnace_search/results.py` | 装配可访问的检索结果与证据信息 |
| `tidefurnace_search/qrels.py` | 验证查询级相关性判断和等级定义 |
| `tidefurnace_search/gain.py` | 计算显式衰减的等级相关性收益 |
| `tidefurnace_search/ndcg.py` | 按理想等级序列归一化排序收益 |
| `tidefurnace_search/recall_metric.py` | 测量正相关通告进入指定深度的比例 |
| `tidefurnace_search/reciprocal.py` | 给首次相关通告的名次分配倒数分数 |
| `tidefurnace_search/judged_depth.py` | 度量排名可被已评资料解释的比例 |
| `tidefurnace_search/measures.py` | 基于唯一的排名和共同深度计算四类质量指标 |
| `tidefurnace_search/evaluation.py` | 逐条运行查询判断并输出宏平均 |
| `tidefurnace_search/search.py` | 协同约束、召回、融合、证据和结果深度 |
| `tidefurnace_search/fleet.py` | 在检索前解析通告修订的时间、机身序列号、固件与撤回范围 |
| `tidefurnace_search/switchreport/loader.py` | 解析盲试登记、配额与两版离线结果的 JSON 输入 |
| `tidefurnace_search/switchreport/engine.py` | 逐工单判定净改善/净退步/平局、班组汇总并裁决换版结论 |
| `tidefurnace_search/switchreport/randomization.py` | 在配额约束的全部分配上做精确子集和计数与双侧随机化概率 |
| `tidefurnace_search/switchreport/cli.py` | 读取盲试 JSON 并输出报告 JSON 与中文文本摘要 |

用户可通过 `__init__.py` 导出的入口直接组合上述模块。示例数据及调用方式位于 `examples/demo.py`。验证覆盖离线示例的计算结果、边界和拒绝行为。自动化测试套件延后维护。
