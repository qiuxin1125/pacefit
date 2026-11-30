# ADR-001：前端用 FastAPI 托管的原生 JS SPA，不用 Next.js

日期：2026-06-12 ｜ 状态：已采纳 ｜ 偏离 PRD §6.1

## 背景

PRD 技术栈选型为 Next.js 14 + TypeScript + Tailwind + shadcn/ui。

## 决策

MVP 阶段改为：`frontend/` 下原生 HTML/JS/CSS 三个文件，由 FastAPI `StaticFiles` 直接托管，单进程单端口。

## 理由

1. **消灭一整条故障链**：无 node_modules、无构建、无前后端跨域、无双进程编排；
   `uvicorn` 一条命令起整个产品，符合「自用 ≥30 天」的运维成本目标。
2. **MVP 的复杂度在 Skill 层不在 UI 层**：5 个视图 + 3 个弹窗，原生 JS ~600 行
   完全可控；Next.js 的增量价值（SSR/路由/生态）在单页工具上用不到。
3. **离线优先**：不依赖任何 CDN（Tailwind CDN 也不用），断网可用。

## 代价与回退

- 放弃了组件化与类型检查；若 V1.1 视图数量翻倍或引入多用户，迁移到 Next.js，
  API 层无需改动（前后端已通过 REST 解耦）。
