"""reschedule Skill：延期任务 + 剩余时间 → 新任务分布（PRD §5.6）。

策略：spread3 延期任务按优先级填入未来 3 天空闲（默认）/ weekend 周末密集补 /
pushback 整体延后 / drop_p2 部分放弃（砍 P2）。
重排前返回 before/after 对比，用户确认后才落库。
"""
from datetime import date, datetime, timedelta
from typing import List, Tuple

from .. import busy_calendar, scheduler


def find_overdue(conn, now: datetime) -> List[dict]:
    rows = conn.execute(
        """SELECT ti.id AS instance_id, ti.task_id, ti.scheduled_start, ti.scheduled_end,
                  t.title, t.priority, t.preferred_time
           FROM task_instance ti JOIN task t ON t.id = ti.task_id
           WHERE ti.status = 'scheduled' AND ti.scheduled_end < ?
           ORDER BY ti.scheduled_start""",
        (now.isoformat(sep=" "),)).fetchall()
    return [dict(r) for r in rows]


def _future_busy(conn, now: datetime) -> List[Tuple[datetime, datetime]]:
    rows = conn.execute(
        """SELECT scheduled_start, scheduled_end FROM task_instance
           WHERE status IN ('scheduled','doing') AND scheduled_end >= ?""",
        (now.isoformat(sep=" "),)).fetchall()
    scheduled = [(datetime.fromisoformat(r["scheduled_start"]),
                  datetime.fromisoformat(r["scheduled_end"])) for r in rows]
    return scheduled + busy_calendar.intervals(conn)


def _minutes(item: dict) -> int:
    s = datetime.fromisoformat(item["scheduled_start"])
    e = datetime.fromisoformat(item["scheduled_end"])
    return max(1, int((e - s).total_seconds() // 60))


def plan_reschedule(conn, settings: dict, strategy: str, now: datetime):
    """返回 (overdue, new_instances, dropped, unscheduled)，不落库。"""
    overdue = find_overdue(conn, now)
    if not overdue:
        return [], [], [], []

    dropped = [o for o in overdue if strategy == "drop_p2" and o["priority"] == "P2"]
    todo = [o for o in overdue if o not in dropped]

    tasks = [{"id": o["task_id"], "title": o["title"], "estimated_min": _minutes(o),
              "priority": o["priority"], "preferred_time": o["preferred_time"] or "any",
              "sort_order": i, "_instance_id": o["instance_id"]}
             for i, o in enumerate(todo)]

    today = now.date()
    if strategy == "weekend":
        # 未来 14 天内的周末
        days = [today + timedelta(days=i) for i in range(1, 15)]
        days = [d for d in days if d.weekday() >= 5]
        start, end = (days[0], days[-1]) if days else (today + timedelta(days=1), today + timedelta(days=7))
        slots = [s for s in scheduler.build_slots(start, end, settings, _future_busy(conn, now), now)
                 if s.start.date() in set(days)]
    elif strategy == "pushback":
        last = conn.execute(
            "SELECT MAX(scheduled_end) AS m FROM task_instance WHERE status='scheduled'").fetchone()["m"]
        anchor = datetime.fromisoformat(last).date() if last else today
        slots = scheduler.build_slots(anchor, anchor + timedelta(days=14), settings,
                                      _future_busy(conn, now), now)
    else:  # spread3 / drop_p2：未来 3 天
        slots = scheduler.build_slots(today, today + timedelta(days=3), settings,
                                      _future_busy(conn, now), now)

    new_instances, unscheduled = scheduler.schedule(tasks, slots)
    return overdue, new_instances, dropped, unscheduled


def apply_reschedule(conn, overdue: List[dict], new_instances: List[dict],
                     dropped: List[dict]):
    for o in overdue:
        status = "skipped" if o in dropped else "rescheduled"
        conn.execute("UPDATE task_instance SET status=? WHERE id=?", (status, o["instance_id"]))
        if o in dropped:
            conn.execute("UPDATE task SET status='cancelled' WHERE id=?", (o["task_id"],))
    for ins in new_instances:
        conn.execute(
            """INSERT INTO task_instance (task_id, scheduled_start, scheduled_end, status)
               VALUES (?,?,?, 'scheduled')""",
            (ins["task_id"], ins["start"].isoformat(sep=" "), ins["end"].isoformat(sep=" ")))
        conn.execute("UPDATE task SET status='scheduled' WHERE id=? AND status != 'done'",
                     (ins["task_id"],))
