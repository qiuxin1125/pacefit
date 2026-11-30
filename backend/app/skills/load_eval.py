"""load-eval Skill：任务树 + 时间预算 + 历史完成率 → 完成概率（PRD §5.3）。

启发式公式（PRD §6.2 决策2，非 ML、可解释）：
    有效容量 = 日历空闲总量 × 历史完成率 × (1 - 20% 缓冲) × 精力衰减系数
    完成概率 = sigmoid(有效容量 / 任务总量)
输出必含 ≥3 个可解释因子 + 瓶颈说明 + 3 条可一键应用的调整建议（PRD §11.1）。
"""
import math
from datetime import date, timedelta
from typing import List, Tuple

from ..scheduler import build_slots
from ..schemas import (FeasibilityFactor, FeasibilityReport, ParsedPlan,
                       ParsedTask, Suggestion)

BUFFER = 0.20          # 缓冲系数：预留 20% 应对延期
DECAY_STREAK = 5       # 连续高强度天数阈值
HIGH_LOAD_RATIO = 0.85 # 单日利用率超过该值视为高强度


def flatten_leaves(tasks: List[ParsedTask]) -> List[ParsedTask]:
    leaves = []
    for t in tasks:
        if t.children:
            leaves.extend(flatten_leaves(t.children))
        else:
            leaves.append(t)
    return leaves


def daily_capacity(d: date, settings: dict) -> int:
    return sum(slot.minutes for slot in build_slots(d, d, settings, []))


def _probability(ratio: float) -> int:
    """容量/需求比 → 完成概率。ratio=1 时 50%，1.5 时 ~85%，0.6 时 ~20%。"""
    return max(1, min(99, round(100 / (1 + math.exp(-3.5 * (ratio - 1))))))


def _simulate(total_min: int, days: List[date], caps: list[int],
              completion_rate: float) -> Tuple[List[str], float]:
    """把任务总量按比例摊到每天，找过载瓶颈 + 计算精力衰减系数。"""
    cap_sum = sum(caps) or 1
    bottlenecks, streak, max_streak = [], 0, 0
    week_over = {}
    for d, cap in zip(days, caps):
        demand = total_min * (cap / cap_sum) / max(completion_rate, 0.1)
        util = demand / cap if cap else 0.0
        if util >= HIGH_LOAD_RATIO:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
        if util > 1.0 + BUFFER:
            wk = (d - days[0]).days // 7 + 1
            week_over.setdefault(wk, 0)
            week_over[wk] += demand - cap
    for wk, over in sorted(week_over.items())[:3]:
        bottlenecks.append(f"第{wk}周日均需求超出空闲约 {round(over / 7 / 60, 1)} 小时，存在过载风险")
    decay = 1.0 if max_streak <= DECAY_STREAK else max(0.85, 1 - 0.02 * (max_streak - DECAY_STREAK))
    if max_streak > DECAY_STREAK:
        bottlenecks.append(f"连续 {max_streak} 天高强度安排，按精力衰减系数 {decay:.2f} 降权")
    return bottlenecks, decay


def evaluate(plan: ParsedPlan, settings: dict, completion_rate: float = 0.7,
             *, daily_capacities: dict[date, int] | None = None) -> FeasibilityReport:
    leaves = flatten_leaves(plan.tasks)
    total_min = sum(max(t.estimated_min, 0) for t in leaves)
    start = date.fromisoformat(plan.start_date)
    end = date.fromisoformat(plan.end_date)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    caps = ([daily_capacity(d, settings) for d in days] if daily_capacities is None
            else [daily_capacities.get(d, 0) for d in days])
    capacity = sum(caps)

    bottlenecks, decay = _simulate(total_min, days, caps, completion_rate)
    if total_min and not capacity:
        bottlenecks.append("计划日期里没有可用时间，可调整日期或每日可用时段。")
    effective = int(capacity * completion_rate * (1 - BUFFER) * decay)
    ratio = effective / total_min if total_min else 2.0
    prob = _probability(ratio)
    level = "green" if prob >= 70 else ("yellow" if prob >= 40 else "red")

    factors = [
        FeasibilityFactor(
            name="时间预算", value=f"{capacity} 分钟",
            detail=(f"{len(days)} 天内可用时段扣除已有占用后的总量" if daily_capacities is not None
                    else f"{len(days)} 天内按可用时段设置计算的总量")),
        FeasibilityFactor(
            name="历史完成率", value=f"{round(completion_rate * 100)}%",
            detail="过往任务「计划 vs 实际」滚动 30 天比例，首次使用按 70% 兜底"),
        FeasibilityFactor(
            name="任务密度", value=f"{round(total_min / 60, 1)}h / {round(effective / 60, 1)}h",
            detail=f"任务总量 ÷ 有效容量 = {round(total_min / effective * 100) if effective else '∞'}%"
                   if effective else "有效容量为 0"),
        FeasibilityFactor(
            name="缓冲系数", value=f"{int(BUFFER * 100)}%",
            detail="预留 20% 时间应对延期与意外"),
        FeasibilityFactor(
            name="精力衰减", value=f"×{decay:.2f}",
            detail="连续高强度天数 > 5 天时对容量降权" if decay < 1 else "未触发（节奏健康）"),
    ]

    # ---- 三条调整建议，均可一键应用 ----
    suggestions: List[Suggestion] = []
    cur_weeks = max(1, round(len(days) / 7))
    daily_eff = effective / len(days) if days else 1
    if daily_eff > 0 and len(days) < 364:
        need_days = math.ceil(total_min * 1.35 / daily_eff)
        new_weeks = min(52, max(cur_weeks + 1, math.ceil(need_days / 7)))
        new_end = start + timedelta(days=new_weeks * 7 - 1)
        new_ratio = (effective / len(days) * (new_weeks * 7)) / total_min if total_min else 2
        suggestions.append(Suggestion(
            id="extend", title=f"延长周期至 {new_weeks} 周",
            detail=f"结束日期调整为 {new_end.isoformat()}，节奏更从容",
            new_probability=_probability(new_ratio),
            action={"type": "extend", "end_date": new_end.isoformat()}))

    p2_min = sum(t.estimated_min for t in leaves if t.priority == "P2")
    if p2_min > 0:
        new_ratio = effective / max(total_min - p2_min, 1)
        suggestions.append(Suggestion(
            id="drop_p2", title=f"砍掉 {sum(1 for t in leaves if t.priority == 'P2')} 个 P2 可选任务",
            detail=f"释放 {round(p2_min / 60, 1)} 小时，聚焦核心目标",
            new_probability=_probability(new_ratio),
            action={"type": "drop_p2"}))

    extra = 45
    new_capacity = capacity + extra * len(days)
    new_ratio = (new_capacity * completion_rate * (1 - BUFFER) * decay) / total_min if total_min else 2
    suggestions.append(Suggestion(
        id="boost", title=f"每天多挤出 {extra} 分钟",
        detail="如通勤听课/午休阅读，把碎片时间纳入预算",
        new_probability=_probability(new_ratio),
        action={"type": "boost_daily", "extra_min": extra}))

    suggestions = sorted(suggestions, key=lambda s: -s.new_probability)[:3]

    if prob >= 70:
        summary = f"可行性估算 {prob}/100。按当前假设，时间预算有余量。"
    elif prob >= 40:
        summary = f"可行性估算 {prob}/100。任务量接近有效容量，建议先核对估时与可用时间。"
    else:
        summary = f"可行性估算 {prob}/100。按当前假设，任务量与有效容量差距较大。"

    return FeasibilityReport(
        probability=prob, level=level, summary=summary, factors=factors,
        bottlenecks=bottlenecks or ["未发现明显单周过载"], suggestions=suggestions,
        total_task_min=total_min, capacity_min=capacity,
        effective_capacity_min=effective)
