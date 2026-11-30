# ADR-002：解析双引擎——LLM 主路径 + 规则引擎离线降级

日期：2026-06-12 ｜ 状态：已采纳 ｜ 对应 PRD §6.2 决策1、§10 风险「API 配额/成本超支」

## 决策

`plan_parse.parse()` 内部按 `llm.available_engine()` 路由：

- 有 `ANTHROPIC_API_KEY` → Claude structured output（prompt 约束 JSON schema）
- 有 `ARK_API_KEY` → 豆包兜底
- 无 Key / 调用失败 / JSON 解析失败 → **规则引擎**（周标题分组 + bullet 抽取 +
  时长/优先级/时段正则 + 经验值兜底 + 模糊表达三段式兜底）

两条路径输出同一个 `ParsedPlan` Pydantic 模型，下游完全无感。

## 理由

1. PRD 风险表明确要求豆包兜底降级；再往下一层（无任何 Key）也应可用，
   否则开发、测试、演示全被 API 可用性绑架。
2. 测试全部走离线路径 → CI 零成本、零抖动。
3. 规则引擎同时充当 LLM 输出失败的安全网，解析永不 500。

## 代价

规则引擎对自由文本的拆解质量低于 LLM（不会语义拆分模糊任务，只有模板兜底）；
前端用引擎徽标明示当前模式，不假装智能。
