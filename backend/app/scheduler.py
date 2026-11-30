"""排程算法（PRD §5.4）：贪心填充。

策略：优先级降序 + 推荐时段优先；任务间 ≥15 分钟缓冲；
与现有日程冲突时不覆盖、向后顺延；超长任务自动拆成多个 task_instance。
"""
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import List, Optional, Tuple

BUFFER_MIN = 15      # 任务间缓冲
MIN_CHUNK = 25       # 低于该时长的碎片不排
MAX_CHUNK = 150      # 单次专注上限，超过自动拆分


@dataclass
class Slot:
    start: datetime
    end: datetime

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)

    @property
    def tod(self) -> str:
        h = self.start.hour
        return "morning" if h < 12 else ("afternoon" if h < 18 else "evening")


def build_slots(start: date, end: date, settings: dict,
                busy: List[Tuple[datetime, datetime]],
                not_before: Optional[datetime] = None) -> List[Slot]:
    """按可用时段模板生成空闲槽，并扣掉已占用区间（只读现有事件，不覆盖）。"""
    slots: List[Slot] = []
    d = start
    while d <= end:
        windows = json.loads(settings["weekend_windows"] if d.weekday() >= 5
                             else settings["weekday_windows"])
        for w_start, w_end in windows:
            h1, m1 = map(int, w_start.split(":"))
            h2, m2 = map(int, w_end.split(":"))
            s = datetime.combine(d, time(h1, m1))
            e = datetime.combine(d, time(h2, m2))
            if not_before and e <= not_before:
                continue
            if not_before and s < not_before:
                s = not_before
            if e > s:
                slots.append(Slot(s, e))
        d += timedelta(days=1)

    slots = _merge_slots(slots)
    for b_start, b_end in sorted(busy):
        b_start -= timedelta(minutes=BUFFER_MIN)
        b_end += timedelta(minutes=BUFFER_MIN)
        nxt: List[Slot] = []
        for slot in slots:
            if b_end <= slot.start or b_start >= slot.end:
                nxt.append(slot)
                continue
            if slot.start < b_start:
                nxt.append(Slot(slot.start, b_start))
            if b_end < slot.end:  # 冲突部分向后顺延：保留占用之后的剩余空间
                nxt.append(Slot(b_end, slot.end))
        slots = [s for s in nxt if s.minutes > 0]
    return sorted(slots, key=lambda s: s.start)


def _merge_slots(slots: List[Slot]) -> List[Slot]:
    """重叠或相接的可用时段只计算一次。"""
    merged: List[Slot] = []
    for slot in sorted(slots, key=lambda s: s.start):
        if merged and slot.start <= merged[-1].end:
            merged[-1].end = max(merged[-1].end, slot.end)
        else:
            merged.append(Slot(slot.start, slot.end))
    return merged


_PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}


def schedule(tasks: List[dict], slots: List[Slot]) -> Tuple[List[dict], List[dict]]:
    """tasks: [{id,title,estimated_min,priority,preferred_time,sort_order}]
    返回 (instances, unscheduled)。instances: [{task_id, start, end}]。"""
    ordered = sorted(tasks, key=lambda t: (_PRIORITY_ORDER.get(t.get("priority", "P1"), 1),
                                           t.get("sort_order", 0)))
    instances, unscheduled = [], []
    for task in ordered:
        remaining = int(task.get("estimated_min") or 60)
        pref = task.get("preferred_time", "any")
        while remaining > 0:
            eligible = [s for s in slots if
                        (not task.get("earliest") or s.start.date() >= task["earliest"])
                        and (not task.get("latest") or s.start.date() <= task["latest"])]
            slot = _pick_slot(eligible, pref, min(MIN_CHUNK, remaining))
            if slot is None:
                break
            chunk = min(remaining, slot.minutes, MAX_CHUNK)
            s = slot.start
            instances.append({"task_id": task["id"], "title": task["title"],
                              "start": s, "end": s + timedelta(minutes=chunk)})
            slot.start = s + timedelta(minutes=chunk + BUFFER_MIN)
            remaining -= chunk
        if remaining > 0:
            unscheduled.append({"task_id": task["id"], "title": task["title"],
                                "remaining_min": remaining})
        slots[:] = [s for s in slots if s.minutes > 0]
    return instances, unscheduled


def _pick_slot(slots: List[Slot], pref: str, minimum: int) -> Optional[Slot]:
    if pref != "any":
        for s in slots:
            if s.minutes >= minimum and s.tod == pref:
                return s
    for s in slots:
        if s.minutes >= minimum:
            return s
    return None
