# citation key 的 Extra 旧键回落与同批重复键警告

- 状态：已采纳
- 决策者：人类（2026-12-09 批准 Agent lead 提出的 issue #5 修复与 Extra 兼容方案）
- 日期：2026-12-09
- 涉及：`get_citation_items` 的 citation_key 取键顺序、结果中的 `warnings` 字段
- 相关：GitHub issue #5（同批重复 citation key 无提示）；参考提交 9dce136（issue #5）、1d65ad6（Extra 回落）

## 背景

Pandoc/LaTeX 用户通过 `citation_key` 生成引用。两个真实场景暴露了问题：

1. 同一批请求里两篇不同文献的 `citationKey` 都是 `dup2021`（实测 Zotero 10.0.6）。`get_citation_items` 对两条都返回 `status: "ok"`，没有任何冲突提示；用 Pandoc 引用时，文中两处引用只会解析到同一篇文献，用户拿到错误的引用却无感知。
2. Better BibTeX 8.0 以前把 citation key 存在 Extra 里，格式为 `Citation Key: <key>`。Zotero 不把这一行迁移到原生 `citationKey` 字段，所以这些条目按当时的取键顺序（原生 → CSL）返回 `citation_key: null`，明明库里有键却拿不到。

## 决定

1. **取键顺序改为三级回落：原生 `citationKey` → CSL 的 `citation-key` → Extra 整行匹配。** Extra 匹配用正则 `^[ \t]*(?:citation[ -]?key|bibtex)[ \t]*:[ \t]*(\S+)[ \t]*$`（忽略大小写、MULTILINE，只匹配整行），接受 `Citation Key:`、`citation key:`、`citation-key:`、`bibtex:` 等前缀；键后必须紧跟行尾，只含一个词（`Citation Key: two words` 不算），出现在句子中间的不算。原生字段有值时不读 Extra。
2. **同批重复 citation key 警告。** 循环结束后按 `citation_key` 分组（只对 status 为 ok 且 `citation_key` 非 None 的条目）；某键映射到 ≥2 个不同条目 key 时，每个受影响条目带 `warnings`，形如 `{"code": "DUPLICATE_CITATION_KEY", "message": "Other items in this batch share this citation_key; Pandoc/LaTeX citations would resolve to only one of them.", "item_keys": [冲突的其他条目 key]}`。同一条目 key 重复输入不算冲突；error 条目不参与；只检查本批次，不做全库扫描。模型上 `warnings` 不设置时不出现在输出里（同批无冲突时结果保持原样）。

## 理由

- Extra 的读法与 Zotero 官方 CSL JSON 导出器（`CSL JSON.js` 第 158 行的 `citation key` 行匹配）以及 Better BibTeX 本身的接受范围一致，不引入私有解析规则；用户库里的键与 Pandoc 导出的键因此保持同一来源。
- 重复警告只查本批次：一条查询天然就是一次引用批次，Pandoc 也是按批次消费 `citation_key`；全库扫描会显著增加请求量和延迟，而且库级键冲突是 Zotero 数据卫生问题，超出本工具职责。本批发现即提示，成本是一次内存内字典比较。
- 警告不改变任何条目的 `status`：两条引用数据本身都是有效的，冲突只在"两件候选指向同一个键"时才出现，由调用方（Pandoc 集成）决定如何处理。

## 考虑过的选项

- **Extra 键读不到时直接报错：不采用。** 对旧版 BBT 用户这等于让明明有键的条目返回失败，破坏可用性；此前已按"没有键返回 null"设计，报错会改变契约。
- **Extra 键只做 `Citation Key:` 精确前缀：不采用。** BBT 与官方导出器都接受 `citation-key:`、`citation-key` 空格变体等写法；只认一种前缀会让另一部分老库继续拿不到键，且整行匹配本身已经避免了误吞正文。
- **重复键改为报错或整批失败：不采用。** 两条引用数据都是真实有效的，报错会让 Pandoc 一次引用失败；警告保持逐项结果可用，把选择权留给调用方。
- **全库扫描重复键：不采用，见理由。** 一次 `get_citation_items` 最多 50 个键，全库扫描需要额外请求；库级卫生不是本工具的范围。

## 重新评估的触发条件

- Zotero 开始把 Extra 里的 `Citation Key:` 行迁移到原生字段，或 Better BibTeX 改变存储位置。
- 实际使用证明只查本批次不够（例如调用方跨批次拼装引文，需要库级检测），届时需要新的 ADR 决定是否扩为库级扫描。
- 出现必须区分"警告"与"失败"的下游消费者，或 warning 的 `code` 集合需要扩展（届时新增 code 而非改变现有语义）。
