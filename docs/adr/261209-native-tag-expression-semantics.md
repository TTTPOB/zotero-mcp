# 本地标签表达式语义对齐 Zotero 本地 API

- 状态：已采纳
- 决策者：Agent（lead，2026-12-09）
- 日期：2026-12-09
- 涉及：`search_items` 的 `tag_scope="parent"` / `"either"` 本地标签过滤、`-tag` 排除语法、相关文档

## 背景

`search_items` 的 `tag_scope` 有三种取值：`matched_item`（默认）把标签交给 Zotero 原生过滤；`parent` 和 `either` 在当前原生页内由本项目本地过滤命中对象或父条目的标签。`_tag_expression_matches` 此前的实现规则是：按 `||` 拆分后对每个分支单独处理开头的 `-` 否定，区分大小写。这与 Zotero 本地 API 的真实规则（`server_localAPI.js` 的 `buildSearchFromSearchSyntax`，标签比较使用 `COLLATE NOCASE`）不一致。同一个 `tags` 表达式在 `matched_item` 与 `parent`/`either` 下可能给出不同结果：`-a || b` 在本地路径下的否定只作用于单个分支；本地路径也不支持以 `-` 开头的字面标签转义。

## 决定

`_tag_expression_matches` 重写为按 Zotero 源码 `buildSearchFromSearchSyntax` 逐条对照实现的三条规则：

1. 表达式开头是 `-` 时去掉它，并置 negate = True。
2. 去掉否定号后若以 `\-` 开头，去掉该反斜杠，剩余部分是以 `-` 开头的字面标签（如 `-\-reading` 排除标签 `-reading`）。
3. 剩余部分按 `||` 拆分、各段 strip，作为候选列表；空分支同样保留（如 `-a ||` 恒为真），与上游一致；每个候选单独应用 negate（negate 时判断“缺少该标签”，否则判断“拥有该标签”），再以 OR 合并，即 `any`。因此 `-a || b` 表示缺少 a 或缺少 b。标签比较像 SQLite `COLLATE NOCASE`，只对 ASCII 字母不区分大小写。

## 理由

同一 `tags` 参数在不同 `tag_scope` 下必须给出一致的结果，否则调用者要按取值记忆两套语法。对齐 Zotero 本地 API 后，本地过滤与原生过滤以及 Zotero 界面中的搜索行为一致，文档可以用一套规则描述。

## 考虑过的选项

- **保留旧语义并在文档中说明差异：不采用。** 旧语义本身是陷阱：同一表达式换个 `tag_scope` 结果就不同，`-a || b` 的否定作用范围与原生不符，且大小写敏感；保留会继续要求调用者额外记忆这些差异。
- **对齐 Zotero 本地 API：采用**（本决定）。规则来自 Zotero 源码，已核对 `server_localAPI.js` 的 `buildSearchFromSearchSyntax` 与 `search.js` 的 `COLLATE NOCASE`。

## 重新评估的触发条件

- Zotero 改变本地 API 的标签表达式语法（`-`/`\-` 转义、`||` 结合方式或大小写规则）。
- 实际使用证明本地过滤与原生过滤之间仍有用户可感知的、未被上述规则覆盖的差异。
