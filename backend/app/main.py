"""PaceFit API（PRD §4.2 后端模块：导入解析 / 负荷评估 / 排程 / 资源匹配 / 再规划）。

单用户 MVP：无鉴权，FastAPI 同时托管静态前端。日历同步以 .ics 导出实现
（PRD §5.4 授权失败兜底通道），OAuth 双向同步留作 V1.1。
"""
import json
import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import busy_calendar, db, ics_export, scheduler, seed_resources
from .schemas import (CalendarImportRequest, ConfirmPlanRequest, EvalRequest, InstanceAction, FillRequest,
                      ParseRequest, RescheduleRequest, ResourceSubmit)
from .skills import load_eval, plan_parse, reschedule, resource_match
from . import llm

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(_app):
    db.init_db()
    with db.get_db() as conn:
        seed_resources.seed_if_empty(conn)
    yield


app = FastAPI(title="PaceFit", version="0.1.0", lifespan=lifespan)


def _settings(conn) -> dict:
    return dict(conn.execute("SELECT * FROM settings WHERE user_id=1").fetchone())


def _profile(conn) -> dict:
    return dict(conn.execute("SELECT * FROM load_profile WHERE user_id=1").fetchone())


def _update_load_profile(conn):
    """完成率反哺（PRD §5.6）：滚动 30 天「计划 vs 实际」。样本 <5 时按 70% 兜底。"""
    since = (datetime.now() - timedelta(days=30)).isoformat(sep=" ")
    row = conn.execute(
        """SELECT SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS done,
                  COUNT(*) AS total
           FROM task_instance
           WHERE scheduled_end < ? AND scheduled_end > ?
             AND status IN ('done','skipped','rescheduled','scheduled')""",
        (datetime.now().isoformat(sep=" "), since)).fetchone()
    if row["total"] and row["total"] >= 5:
        rate = max(0.1, min(1.0, row["done"] / row["total"]))
        conn.execute("UPDATE load_profile SET completion_rate=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=1",
                     (rate,))


# ---------- 导入与评估 ----------

@app.post("/api/parse")
def api_parse(req: ParseRequest):
    if not req.text.strip():
        raise HTTPException(400, "请粘贴对话内容")
    plan = plan_parse.parse(req.text, today=busy_calendar.local_now().date())
    return plan


@app.post("/api/evaluate")
def api_evaluate(req: EvalRequest):
    with db.get_db() as conn:
        conn.execute("BEGIN")
        settings = _settings(conn)
        rate = _profile(conn)["completion_rate"]
        start, end = _plan_dates(req.plan)
        now = busy_calendar.local_now()
        slots, calendar_minutes = _schedule_slots(conn, settings, start, end, now, measure=True)
        capacities = {}
        for slot in slots:
            day = slot.start.date()
            capacities[day] = capacities.get(day, 0) + slot.minutes
        report = load_eval.evaluate(req.plan, settings, rate, daily_capacities=capacities)
        instances, unscheduled = _schedule_draft(start, _plan_tasks(req.plan.tasks), slots)
        snapshot = busy_calendar.summary(conn)
    return {
        **report.model_dump(),
        "preview": {"instances": sorted(instances, key=lambda row: row["start"]),
                    "unscheduled": unscheduled,
                    "calendar_minutes": calendar_minutes,
                    "calendar": snapshot,
                    "token": _preview_token(req.plan, instances, unscheduled)},
    }


@app.get("/api/engine")
def api_engine():
    return {"engine": llm.available_engine()}


# ---------- 计划入库 + 排程 ----------

def _plan_dates(plan) -> tuple[date, date]:
    try:
        start, end = date.fromisoformat(plan.start_date), date.fromisoformat(plan.end_date)
    except ValueError as exc:
        raise HTTPException(422, "请输入有效的开始和结束日期") from exc
    if not 0 <= (end - start).days < 366:
        raise HTTPException(422, "结束日期不能早于开始日期，计划最多 366 天")
    return start, end


def _plan_tasks(tasks, insert=None) -> list[dict]:
    leaves = []
    order = 0

    def visit(task, parent_id=None, week=None):
        nonlocal order
        order += 1
        task_id = insert(task, parent_id, order) if insert else order
        if task.children:
            match = re.match(r"^第([1-9]\d*)周(?:[：:]|$)", task.title)
            if match and int(match[1]) <= 52:
                week = int(match[1])
            for child in task.children:
                visit(child, task_id, week)
        elif task.estimated_min > 0:
            leaves.append({"id": task_id, "title": task.title, "estimated_min": task.estimated_min,
                           "priority": task.priority, "preferred_time": task.preferred_time,
                           "sort_order": order, "tags": task.tags, "week": week})

    for task in tasks:
        visit(task)
    return leaves


def _schedule_slots(conn, settings, start, end, now, *, measure=False):
    if now.second or now.microsecond:
        now = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    busy_rows = conn.execute(
        "SELECT scheduled_start, scheduled_end FROM task_instance WHERE status IN ('scheduled','doing')"
    )
    busy = [(datetime.fromisoformat(row["scheduled_start"]), datetime.fromisoformat(row["scheduled_end"]))
            for row in busy_rows]
    external = busy_calendar.intervals(conn)
    start = max(start, now.date())
    slots = scheduler.build_slots(start, end, settings, busy + external, not_before=now)
    removed = 0
    if measure and external:
        original = scheduler.build_slots(start, end, settings, busy, not_before=now)
        removed = max(0, sum(s.minutes for s in original) - sum(s.minutes for s in slots))
    return slots, removed


def _schedule_draft(start, tasks, slots):
    for task in tasks:
        if task["week"] is not None:
            first = start + timedelta(weeks=task["week"] - 1)
            task.update(earliest=first, latest=first + timedelta(days=6))
    instances, unscheduled = scheduler.schedule(tasks, slots)
    weeks = {task["id"]: task["week"] for task in tasks}
    for gap in unscheduled:
        gap["week"] = weeks[gap["task_id"]]
    return instances, unscheduled


def _preview_token(plan, instances, unscheduled):
    schedule = [(row["title"], row["start"].isoformat(), row["end"].isoformat()) for row in instances]
    gaps = [(row["title"], row["remaining_min"], row["week"]) for row in unscheduled]
    data = json.dumps([plan.model_dump(), schedule, gaps], sort_keys=True)
    return sha256(data.encode()).hexdigest()


@app.post("/api/plans")
def api_confirm_plan(req: ConfirmPlanRequest):
    p = req.plan
    start, end = _plan_dates(p)
    now = busy_calendar.local_now()
    with db.get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        settings = _settings(conn)
        if req.preview_token:
            slots, _ = _schedule_slots(conn, settings, start, end, now)
            instances, gaps = _schedule_draft(start, _plan_tasks(p.tasks), slots)
            if _preview_token(p, instances, gaps) != req.preview_token:
                raise HTTPException(409, "可用时间或计划已更新，请核对新的预览后再保存。")
        cur = conn.execute(
            """INSERT INTO plan (user_id, title, category, goal_desc, source_raw, source_llm,
                                 start_date, end_date, feasibility_score, status)
               VALUES (1,?,?,?,?,?,?,?,?, 'active')""",
            (p.title, p.category, p.goal_desc, "", p.source_llm,
             p.start_date, p.end_date, req.feasibility_score))
        plan_id = cur.lastrowid

        def insert_task(t, parent_id, order):
            cur = conn.execute(
                """INSERT INTO task (plan_id, parent_task_id, title, description, estimated_min,
                                     priority, preferred_time, tags, sort_order, status)
                   VALUES (?,?,?,?,?,?,?,?,?, 'pending')""",
                (plan_id, parent_id, t.title, t.description, t.estimated_min,
                 t.priority, t.preferred_time, ",".join(t.tags), order))
            return cur.lastrowid

        leaves = _plan_tasks(p.tasks, insert_task)

        # 资源匹配：每个叶子任务自动挂 Top3（PRD §5.5 智能匹配）
        resources = db.rows_to_dicts(conn.execute("SELECT * FROM resource").fetchall())
        for leaf in leaves:
            hits = resource_match.match(leaf["title"], leaf["tags"], p.category, resources, top_n=3)
            for h in hits:
                if not h.get("fallback"):
                    conn.execute(
                        "INSERT OR IGNORE INTO task_resource (task_id, resource_id, adopted) VALUES (?,?,1)",
                        (leaf["id"], h["id"]))

        slots, _ = _schedule_slots(conn, settings, start, end, now)
        instances, unscheduled = _schedule_draft(start, leaves, slots)
        _save_instances(conn, instances)

        return {"plan_id": plan_id, "scheduled": len(instances),
                "unscheduled": unscheduled,
                "first_start": min(i["start"] for i in instances).isoformat(sep=" ") if instances else None}


def _save_instances(conn, instances):
    for ins in instances:
        conn.execute(
            "INSERT INTO task_instance (task_id, scheduled_start, scheduled_end) VALUES (?,?,?)",
            (ins["task_id"], ins["start"].isoformat(sep=" "), ins["end"].isoformat(sep=" ")))
        conn.execute("UPDATE task SET status='scheduled' WHERE id=?", (ins["task_id"],))


def _workload(conn, plan_id):
    rows = conn.execute("""
        SELECT t.id, t.title, t.priority, t.preferred_time, t.sort_order, t.estimated_min,
               SUM(COALESCE((strftime('%s',i.scheduled_end)-strftime('%s',i.scheduled_start))/60,0)) AS booked,
               COUNT(CASE WHEN i.status IN ('scheduled','doing') THEN 1 END) AS pending
        FROM task t LEFT JOIN task_instance i ON i.task_id=t.id AND i.status IN ('scheduled','doing','done')
        WHERE t.plan_id=? AND t.status!='cancelled' AND t.estimated_min>0
          AND NOT EXISTS (SELECT 1 FROM task child WHERE child.parent_task_id=t.id)
        GROUP BY t.id ORDER BY t.sort_order""", (plan_id,))
    return [{**row, "remaining_min": max(0, row["estimated_min"] - row["booked"])} for row in rows]


def _plan_progress(workload):
    return {"total": len(workload), "done": sum(
        row["remaining_min"] == 0 and row["pending"] == 0 for row in workload)}


@app.get("/api/plans")
def api_list_plans():
    with db.get_db() as conn:
        plans = db.rows_to_dicts(conn.execute(
            "SELECT * FROM plan ORDER BY created_at DESC, id DESC").fetchall())
        for p in plans:
            p["progress"] = _plan_progress(_workload(conn, p["id"]))
        return plans


@app.get("/api/plans/{plan_id}")
def api_plan_detail(plan_id: int):
    with db.get_db() as conn:
        plan = conn.execute("SELECT * FROM plan WHERE id=?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(404, "plan not found")
        tasks = db.rows_to_dicts(conn.execute(
            "SELECT * FROM task WHERE plan_id=? ORDER BY sort_order", (plan_id,)).fetchall())
        imported = busy_calendar.intervals(conn)
        now = busy_calendar.local_now()
        for t in tasks:
            t["resources"] = db.rows_to_dicts(conn.execute(
                """SELECT r.*, tr.adopted FROM resource r
                   JOIN task_resource tr ON tr.resource_id = r.id WHERE tr.task_id=?""",
                (t["id"],)).fetchall())
            t["instances"] = db.rows_to_dicts(conn.execute(
                "SELECT * FROM task_instance WHERE task_id=? ORDER BY scheduled_start", (t["id"],)).fetchall())
            for instance in t["instances"]:
                start = datetime.fromisoformat(instance["scheduled_start"])
                end = datetime.fromisoformat(instance["scheduled_end"])
                instance["calendar_conflict"] = (
                    instance["status"] == "scheduled" and end > now and
                    any(start < busy_end and end > busy_start for busy_start, busy_end in imported)
                )
        workload = _workload(conn, plan_id)
        gaps = {row["id"]: row["remaining_min"] for row in workload if row["remaining_min"]}
        for t in tasks:
            t["remaining_min"] = gaps.get(t["id"], 0)
            if t["remaining_min"] and t["status"] == "done":
                t["status"] = "pending"
        return {"plan": dict(plan), "tasks": tasks, "remaining_min": sum(gaps.values()),
                "progress": _plan_progress(workload)}


@app.post("/api/plans/{plan_id}/fill")
def api_fill_plan(plan_id: int, req: FillRequest):
    with db.get_db() as conn:
        if req.apply:
            conn.execute("BEGIN IMMEDIATE")
        plan = conn.execute("SELECT end_date FROM plan WHERE id=?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(404, "计划不存在")
        if plan["end_date"] != req.expected_end:
            raise HTTPException(409, "排期已更新，请重新查看计划。")
        now = busy_calendar.local_now()
        start = max(date.fromisoformat(plan["end_date"]) + timedelta(days=1), now.date())
        end = start + timedelta(days=6)
        tasks = [{**row, "estimated_min": row["remaining_min"], "week": None}
                 for row in _workload(conn, plan_id) if row["remaining_min"]]
        slots, _ = _schedule_slots(conn, _settings(conn), start, end, now)
        added, gaps = _schedule_draft(start, tasks, slots)
        if req.apply and added:
            _save_instances(conn, added)
            conn.execute("UPDATE plan SET end_date=? WHERE id=?", (end.isoformat(), plan_id))
        return {"instances": sorted(added, key=lambda row: row["start"]),
                "remaining_min": sum(row["remaining_min"] for row in gaps), "end_date": end}


@app.delete("/api/plans/{plan_id}")
def api_delete_plan(plan_id: int):
    with db.get_db() as conn:
        conn.execute("DELETE FROM task_instance WHERE task_id IN (SELECT id FROM task WHERE plan_id=?)", (plan_id,))
        conn.execute("DELETE FROM task_resource WHERE task_id IN (SELECT id FROM task WHERE plan_id=?)", (plan_id,))
        conn.execute("DELETE FROM task WHERE plan_id=?", (plan_id,))
        conn.execute("DELETE FROM plan WHERE id=?", (plan_id,))
    return {"ok": True}


@app.get("/api/plans/{plan_id}/ics")
def api_plan_ics(plan_id: int):
    with db.get_db() as conn:
        plan = conn.execute("SELECT * FROM plan WHERE id=?", (plan_id,)).fetchone()
        if not plan:
            raise HTTPException(404, "plan not found")
        rows = conn.execute(
            """SELECT ti.id, ti.scheduled_start, ti.scheduled_end, t.title, t.id AS task_id
               FROM task_instance ti JOIN task t ON t.id = ti.task_id
               WHERE t.plan_id=? AND ti.status='scheduled' ORDER BY ti.scheduled_start""",
            (plan_id,)).fetchall()
        events = []
        for r in rows:
            res = conn.execute(
                """SELECT r.title, r.url FROM resource r
                   JOIN task_resource tr ON tr.resource_id=r.id WHERE tr.task_id=?""",
                (r["task_id"],)).fetchall()
            desc = "\n".join([f"资源：{x['title']} {x['url']}" for x in res])
            events.append({"id": r["id"], "title": r["title"],
                           "uid_scope": f"{plan_id}:{plan['created_at']}",
                           "start": datetime.fromisoformat(r["scheduled_start"]).replace(tzinfo=busy_calendar.TIMEZONE),
                           "end": datetime.fromisoformat(r["scheduled_end"]).replace(tzinfo=busy_calendar.TIMEZONE),
                           "description": desc})
        ics = ics_export.build_ics(plan["title"], plan["category"], events)
        return Response(content=ics, media_type="text/calendar",
                        headers={"Content-Disposition": f'attachment; filename="pacefit-plan-{plan_id}.ics"'})


# ---------- 今日视图 / 完成回流 ----------

@app.get("/api/today")
def api_today():
    today = busy_calendar.local_now().date()
    with db.get_db() as conn:
        rows = db.rows_to_dicts(conn.execute(
            """SELECT ti.*, t.title, t.priority, t.tags, t.plan_id, p.title AS plan_title, p.category
               FROM task_instance ti
               JOIN task t ON t.id = ti.task_id JOIN plan p ON p.id = t.plan_id
               WHERE date(ti.scheduled_start) = ? ORDER BY ti.scheduled_start""",
            (today.isoformat(),)).fetchall())
        for r in rows:
            r["resources"] = db.rows_to_dicts(conn.execute(
                """SELECT r.title, r.url, r.type FROM resource r
                   JOIN task_resource tr ON tr.resource_id=r.id WHERE tr.task_id=?""",
                (r["task_id"],)).fetchall())
        overdue = reschedule.find_overdue(conn, datetime.now())
        return {"date": today.isoformat(), "items": rows, "overdue_count": len(overdue)}


@app.post("/api/instances/{instance_id}/done")
def api_instance_done(instance_id: int, body: InstanceAction):
    with db.get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        ins = conn.execute("SELECT * FROM task_instance WHERE id=?", (instance_id,)).fetchone()
        if not ins:
            raise HTTPException(404, "instance not found")
        if ins["status"] == "done":
            return {"ok": True}
        if ins["status"] not in ("scheduled", "doing"):
            raise HTTPException(409, "这个时间块已经跳过或重排。")
        planned = int((datetime.fromisoformat(ins["scheduled_end"]) -
                       datetime.fromisoformat(ins["scheduled_start"])).total_seconds() // 60)
        conn.execute(
            "UPDATE task_instance SET status='done', completion_pct=100, actual_end=? WHERE id=?",
            (datetime.now().isoformat(sep=" "), instance_id))
        conn.execute("INSERT INTO completion_log (user_id, task_instance_id, planned_min, actual_min, feedback) VALUES (1,?,?,?,?)",
                     (instance_id, planned, body.actual_min or planned, body.feedback))
        # 该任务全部实例完成 → 任务完成
        left = conn.execute(
            "SELECT COUNT(*) AS c FROM task_instance WHERE task_id=? AND status IN ('scheduled','doing')",
            (ins["task_id"],)).fetchone()["c"]
        if left == 0:
            task = conn.execute("SELECT plan_id FROM task WHERE id=?", (ins["task_id"],)).fetchone()
            entry = next((row for row in _workload(conn, task["plan_id"]) if row["id"] == ins["task_id"]), None)
            if entry:
                conn.execute("UPDATE task SET status=? WHERE id=?",
                             ("pending" if entry["remaining_min"] else "done", ins["task_id"]))
        _update_load_profile(conn)
    return {"ok": True}


@app.post("/api/instances/{instance_id}/skip")
def api_instance_skip(instance_id: int):
    with db.get_db() as conn:
        changed = conn.execute(
            "UPDATE task_instance SET status='skipped' WHERE id=? AND status IN ('scheduled','doing')",
            (instance_id,))
        if not changed.rowcount:
            raise HTTPException(409, "此时段已更新，请刷新计划。")
        _update_load_profile(conn)
    return {"ok": True}


# ---------- 再规划 ----------

@app.post("/api/reschedule")
def api_reschedule(req: RescheduleRequest):
    now = busy_calendar.local_now()
    with db.get_db() as conn:
        if req.apply:
            conn.execute("BEGIN IMMEDIATE")
        settings = _settings(conn)
        overdue, new_instances, dropped, unscheduled = reschedule.plan_reschedule(
            conn, settings, req.strategy, now)
        result = {
            "overdue": [{"title": o["title"], "was": o["scheduled_start"],
                         "priority": o["priority"]} for o in overdue],
            "dropped": [{"title": d["title"]} for d in dropped],
            "new": [{"title": i["title"], "start": i["start"].isoformat(sep=" "),
                     "end": i["end"].isoformat(sep=" ")} for i in new_instances],
            "unscheduled": unscheduled,
            "applied": False,
        }
        if req.apply and overdue:
            reschedule.apply_reschedule(conn, overdue, new_instances, dropped)
            result["applied"] = True
        return result


# ---------- 资源库 ----------

@app.get("/api/resources")
def api_resources(q: str = "", category: str = ""):
    with db.get_db() as conn:
        sql, args = "SELECT * FROM resource WHERE 1=1", []
        if q:
            sql += " AND (title LIKE ? OR tags LIKE ?)"
            args += [f"%{q}%", f"%{q}%"]
        if category:
            sql += " AND category=?"
            args.append(category)
        sql += " ORDER BY quality_score DESC LIMIT 200"
        return db.rows_to_dicts(conn.execute(sql, args).fetchall())


@app.post("/api/resources")
def api_submit_resource(body: ResourceSubmit):
    title = body.title.strip() or body.url.split("//")[-1].split("/")[0]
    with db.get_db() as conn:
        cur = conn.execute(
            """INSERT INTO resource (title, url, type, category, tags, quality_score, submitted_by)
               VALUES (?,?,?,?,?, 3.5, 1)""",
            (title, body.url, body.type, body.category, body.tags))
        return {"id": cur.lastrowid, "ok": True}


@app.post("/api/tasks/{task_id}/rematch")
def api_rematch(task_id: int):
    with db.get_db() as conn:
        task = conn.execute("SELECT t.*, p.category AS plan_category FROM task t JOIN plan p ON p.id=t.plan_id WHERE t.id=?",
                            (task_id,)).fetchone()
        if not task:
            raise HTTPException(404, "task not found")
        resources = db.rows_to_dicts(conn.execute("SELECT * FROM resource").fetchall())
        tags = [t for t in (task["tags"] or "").split(",") if t]
        hits = resource_match.match(task["title"], tags, task["plan_category"], resources, top_n=5)
        conn.execute("DELETE FROM task_resource WHERE task_id=?", (task_id,))
        for h in hits:
            if not h.get("fallback"):
                conn.execute("INSERT OR IGNORE INTO task_resource (task_id, resource_id, adopted) VALUES (?,?,1)",
                             (task_id, h["id"]))
        return hits


# ---------- 设置与画像 ----------

@app.get("/api/calendar")
def api_calendar_status():
    with db.get_db() as conn:
        return {"calendar": busy_calendar.summary(conn), "timezone": str(busy_calendar.TIMEZONE)}


@app.put("/api/calendar")
def api_import_calendar(body: CalendarImportRequest):
    today = busy_calendar.local_now().date()
    try:
        intervals = busy_calendar.import_intervals(body.text, today)
    except busy_calendar.SnapshotError as exc:
        raise HTTPException(422, str(exc)) from exc
    end = today + timedelta(days=busy_calendar.HORIZON_DAYS - 1)
    with db.get_db() as conn:
        conn.execute("DELETE FROM calendar_busy")
        conn.execute("DELETE FROM calendar_snapshot WHERE id=1")
        conn.execute("INSERT INTO calendar_snapshot(id,start_date,end_date,timezone) VALUES(1,?,?,?)",
                     (today.isoformat(), end.isoformat(), str(busy_calendar.TIMEZONE)))
        conn.executemany("INSERT INTO calendar_busy(start_at,end_at) VALUES(?,?)",
                         [(start.isoformat(sep=" "), stop.isoformat(sep=" ")) for start, stop in intervals])
        return {"calendar": busy_calendar.summary(conn), "timezone": str(busy_calendar.TIMEZONE)}


@app.delete("/api/calendar")
def api_clear_calendar():
    with db.get_db() as conn:
        conn.execute("DELETE FROM calendar_busy")
        conn.execute("DELETE FROM calendar_snapshot WHERE id=1")
    return {"calendar": None, "timezone": str(busy_calendar.TIMEZONE)}


@app.get("/api/settings")
def api_get_settings():
    with db.get_db() as conn:
        s = _settings(conn)
        p = _profile(conn)
        return {"weekday_windows": json.loads(s["weekday_windows"]),
                "weekend_windows": json.loads(s["weekend_windows"]),
                "completion_rate": p["completion_rate"]}


@app.post("/api/settings")
def api_set_settings(body: dict):
    with db.get_db() as conn:
        if "weekday_windows" in body:
            conn.execute("UPDATE settings SET weekday_windows=? WHERE user_id=1",
                         (json.dumps(body["weekday_windows"]),))
        if "weekend_windows" in body:
            conn.execute("UPDATE settings SET weekend_windows=? WHERE user_id=1",
                         (json.dumps(body["weekend_windows"]),))
        if "extra_min" in body:  # 评估建议「每天多挤出 N 分钟」一键应用
            for col in ("weekday_windows", "weekend_windows"):
                windows = json.loads(_settings(conn)[col])
                if windows:
                    h, m = map(int, windows[-1][1].split(":"))
                    total = min(23 * 60 + 45, h * 60 + m + int(body["extra_min"]))
                    windows[-1][1] = f"{total // 60:02d}:{total % 60:02d}"
                    conn.execute(f"UPDATE settings SET {col}=? WHERE user_id=1", (json.dumps(windows),))
    return api_get_settings()


# ---------- 静态前端 ----------

@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
