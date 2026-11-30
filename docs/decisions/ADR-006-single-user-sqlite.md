# ADR-006：单用户免鉴权 + SQLite，表结构保持 PRD §7.2 原样

日期：2026-06-12 ｜ 状态：已采纳

## 决策

- 不接 NextAuth/JWT；`user` 表保留但固定 `id=1`（local@pacefit）
- SQLite 单文件（`data/pacefit.db`），启动自动建表 + 灌种子资源
- 表结构与 PRD §7.2 完全一致（user/plan/task/task_instance/resource/
  task_resource/completion_log/load_profile），额外加 settings 表存可用时段

## 理由

1. PRD 验收目标是「本人连续日用 ≥30 天」，鉴权对单机自用是纯摩擦；
   数据隐私风险（§10）反而因为全本地存储而消除——原始对话不出本机。
2. 保留 user 外键和 PRD 原表结构，意味着 V1.1 升 PostgreSQL + OAuth 时
   只换驱动和登录层，业务 SQL 不动。

## 代价

无多设备同步；用 .ics 导出让「日程」这一最高频消费场景跨设备可用。
