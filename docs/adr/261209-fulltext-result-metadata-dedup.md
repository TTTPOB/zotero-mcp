# 全文分块结果去掉重复元数据

- 状态：已采纳
- 决策者：人类（2026-12-09 批准 issue #3 的不兼容删除）
- 日期：2026-12-09
- 涉及：`get_item_fulltext` / `find_item_fulltext` 结果模型（`IndexCoverage`、`FulltextChunk`、`FulltextFindResult`）、`docs/fulltext-reading.md`
- 相关：issue #3（P3，全文分块的元数据重复）

## 背景

实测 Zotero 10.0.6：`max_characters=300` 时正文 300 字符、响应 771 字符，每块约 470 字符是元数据；`max_characters=20000` 时响应 20,487 字符，开销约 2%；`find_item_fulltext` 默认 20 条、120 字符上下文，单命中 769 字符。

重复来自三处：

1. 结果同时携带 Zotero 原始驼峰字段 `index`（`indexedPages`/`totalPages`/`indexedChars`/`totalChars`）和它的下划线封装 `index_coverage`，同一信息两套命名。
2. `offset_unit`（恒为 `"unicode_code_point"`）和 `offset_base`（恒为 0）是常量，参数说明已声明 zero-based Unicode code point。
3. 分块结果的 `reading_coverage`（`start`/`end`/`total_characters`/`reached_end`/`complete`）完全可由 `offset`、`next_offset`、`total_characters` 推出：start=offset；reached_end ⇔ next_offset 为 null；complete ⇔ offset 为 0 且 next_offset 为 null。另外 find 结果的 `truncated` 与 `has_more` 恒等。

docs/fulltext-reading.md 的“覆盖范围”一节把这些字段写成了契约。删除 FulltextChunk 的字段属于文档与响应的同步变更；FulltextFindResult 旧版本来就没有 reading_coverage，本次只删除 offset_unit、offset_base、index、truncated，属于纯响应清理。

## 决定

1. 删除 `FulltextChunk` 的 `offset_unit`、`offset_base`、`index`、`reading_coverage` 字段。
2. `IndexCoverage` 扩展为 4 个字段：`indexed_pages`、`total_pages`、`indexed_chars`、`total_chars`，前两个来自 `indexedPages`/`totalPages`，后两个来自 `indexedChars`/`totalChars`，只接受 int，缺失为 `null`，不推断。原 `coverage()` 改名为 `index_coverage(response)`，不再构造 `reading_coverage`。
3. `FulltextFindResult` 删除 `offset_unit`、`offset_base`、`index`、`truncated`；旧版本来就没有 `reading_coverage`。`truncated` 与 `has_more` 恒等，只保留 `has_more`。
4. 不保留兼容别名；`docs/fulltext-reading.md` 覆盖范围一节重写，以本 ADR 的实现为准。

## 理由

调用者都是一次性 agent，没有长期依赖固定响应字段的消费者：agent 每次调用时读取实时 schema，删除字段不会破坏任何在线契约。信息不丢：原始 `index` 中实际被读取的只有页数与字符数两类（字符数原先从未出现在下划线字段里），把它们并入 `index_coverage` 后，删除 `index` 不损失任何信息；本次返回范围由 `offset`、`next_offset`、`total_characters` 完整表达，分块的 `reading_coverage` 没有独立信息。响应体积在小额分页时显著下降（约 470 字符/块 → 一行 `index_coverage`），大块读取开销本就只有约 2%。

`index_coverage` 保留 4 字段而不是删光：它回答“Zotero 索引本身覆盖了什么”（页数可能因索引截断而少于文档实际页数），这与“本次返回了什么”是两个问题，后者由 offset/next_offset 表达。缺失仍为 `null`，不从附件类型或页数推断。

## 考虑过的选项

- **保留兼容字段作为过渡：不采用。** 单用户个人工具，没有需要兼容的旧客户端；保留会让每块继续携带约 470 字符重复元数据，并把两套命名固化成契约。此选项由人类在 2026-12-09 评审中明确否决。
- **只删 `index` 保留其余：不采用。** 同样要更新文档契约，`offset_unit`/`offset_base`/`reading_coverage` 仍是重复项，留一半的兼容策略没有可辩护的边界。
- **把常量与范围说明并入结果：不采用。** 参数说明与文档已声明 code point 语义，结果里重复声明无信息量，且 `reading_coverage` 的 `complete` 语义需要调用者重新解释 offset。

## 重新评估的触发条件

- Zotero 的全文响应字段变化（页数/字符数字段缺失或改名），使 `index_coverage` 四个 `null` 常态化，届时可考虑缩减该封装。
- 出现需要持久化响应的真实消费者（缓存、导出、跨会话重放），删除字段造成实际断链。
- 调用者反馈无法区分“Zotero 索引没覆盖到”与“本次没读到末尾”；优先在错误消息中说明，而不是恢复单独的范围汇总字段。

