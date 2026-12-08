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
| 通告批次交付接收 | `python3 -m examples.demo delivery` | 流式接收厂家 XML 交付，逐批签发回执，确认批次按回执范围进入工单检索。 |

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

基线使用生产入口验证，自动化测试套件延后维护。

## 通告批次交付接收

厂家在一条持续传输的 UTF-8 XML 流里依次下发批次，根元素为 `<delivery>`，每个 `<batch>` 携带批次号与默认机型，每个 `<revision>` 携带系列、修订号、正文编号、标题、正文、权限、生效与撤回日期及设备适用范围（序列号区间与固件区间），修订可用 `<model>` 改填机型。协议元素按命名空间 `urn:tidefurnace:delivery:1` 识别，等价前缀写法给出同样的归档内容；标题与正文接受字符数据、内置与数字字符引用及 CDATA；文档类型声明一律拒收。

```python
from tidefurnace_search import DeliveryReceiver

receiver = DeliveryReceiver()
for chunk in chunks:                      # 字节或文本块，可任意切分
    for receipt in receiver.feed(chunk):  # 每个完整批次得到独立回执
        print(receipt.number, receipt.status, receipt.category, receipt.position)
receiver.close()
print(receiver.termination)               # 未终止时为 None
hits = receiver.find_for_ticket(receipt, '"pressure seal"', asset, service_date, role='lead')
```

- 同一交付无论整块、逐字节还是切在多字节字、命名空间前缀、字符引用或 CDATA 结束符之间送达，各批回执的顺序、状态与归档正文一致。
- 格式完整但含重复修订、与已收录正文撞号或无效适用范围的批次被整批拒收，回执给出批次号、问题类别和按文档顺序首个问题字段的起始字节位置，重复项指向后出现的修订；后续合法批次仍可独立接收。
- 文档语法错误、连接结束时仍有未闭合内容、批次原始 XML 超过 64 KiB 或待处理输入超过 256 KiB 缓冲预算时交付终止，终止给出类别与文档字节位置（截断指向输入结束处），已确认批次继续可查。
- 只有成功回执能作为工单查询依据；其可查范围只含截至该回执已确认的批次，工单仍按传入的维修日期判断修订是否生效，后续批次的追溯生效修订不影响凭较早回执的查询。
