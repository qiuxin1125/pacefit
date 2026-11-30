"""核心 Skill 与排程算法的单元测试。

运行：.venv/bin/python -m pytest tests/ -v
全部用例离线可跑（规则引擎路径），不依赖任何 API Key。
"""
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ["PACEFIT_DATA_DIR"] = "/tmp/pacefit-test"

import pytest
from fastapi.testclient import TestClient

from app import busy_calendar, db, ics_export, scheduler, seed_resources
from app.main import app
from app.schemas import ParsedPlan, ParsedTask
from app.skills import load_eval, plan_parse, reschedule, resource_match

REACT_TEXT = """我和Claude聊的计划如下：
# 4周学完 React 计划
第一周：基础
- 学习 JSX 与组件基础（2小时）
- 阅读 React 官方文档入门章节（90分钟）
第二周：Hooks
- useEffect 完全指南精读（必须，2小时）
- 可选：自定义 Hooks 进阶（1小时）
第三周：实战
- 项目实战：开发一个 TodoList
- 复习总结
"""

DEFAULT_SETTINGS = {
    "weekday_windows": '[["19:30","22:00"]]',
    "weekend_windows": '[["09:30","12:00"],["14:00","17:30"]]',
}


# ---------- plan-parse ----------

class TestPlanParse:
    def test_source_detection(self):
        assert plan_parse.detect_source("我和Claude聊的") == "claude"
        assert plan_parse.detect_source("ChatGPT说：") == "chatgpt"
        assert plan_parse.detect_source("豆包给我的计划") == "doubao"
        assert plan_parse.detect_source("随便一段话") == "unknown"

    def test_react_plan(self):
        p = plan_parse.parse(REACT_TEXT, today=date(2026, 6, 12))
        assert p.category == "skill"
        assert p.source_llm == "claude"
        assert p.start_date == "2026-06-12"
        assert p.end_date == "2026-07-09"  # 含首尾共 28 天
        leaves = load_eval.flatten_leaves(p.tasks)
        assert len(leaves) == 6
        by_title = {t.title: t for t in leaves}
        assert by_title["学习 JSX 与组件基础"].estimated_min == 120     # 2小时
        assert by_title["阅读 React 官方文档入门章节"].estimated_min == 90
        assert by_title["useEffect 完全指南精读"].priority == "P0"      # 必须
        assert any(t.priority == "P2" for t in leaves)                  # 可选
        assert by_title["项目实战：开发一个 TodoList"].estimated_min == 180  # 经验兜底

    def test_fuzzy_fallback(self):
        """无结构文本兜底为三段式拆解（PRD §5.2 模糊补全）。"""
        p = plan_parse.parse("我想学一下 Transformer", today=date(2026, 6, 12))
        leaves = load_eval.flatten_leaves(p.tasks)
        assert len(leaves) >= 3
        assert p.category == "skill"

    def test_duration_detection(self):
        """总周期识别：60天=9周；「第一周」不被误判为总周期。"""
        p = plan_parse.parse("考研冲刺60天计划\n第一周：摸底\n- 做一套真题（3小时）\n- 背单词",
                             today=date(2026, 6, 12))
        assert (date.fromisoformat(p.end_date) - date(2026, 6, 12)).days + 1 == 63  # 9 周
        p2 = plan_parse.parse("8周健身减脂计划\n- 慢跑3公里", today=date(2026, 6, 12))
        assert (date.fromisoformat(p2.end_date) - date(2026, 6, 12)).days + 1 == 56

    def test_book_default_8h(self):
        p = plan_parse.parse("读书计划\n- 读完一本书《思考快与慢》", today=date(2026, 6, 12))
        leaves = load_eval.flatten_leaves(p.tasks)
        assert any(t.estimated_min == 480 for t in leaves)


# ---------- load-eval ----------

def _mk_plan(total_hours: float, weeks: int = 1, priority="P1") -> ParsedPlan:
    start = date(2026, 6, 15)  # 周一
    n = max(1, int(total_hours))
    per = int(total_hours * 60 / n)
    return ParsedPlan(
        title="t", category="skill", start_date=start.isoformat(),
        end_date=(start + timedelta(weeks=weeks)).isoformat(),
        tasks=[ParsedTask(title=f"任务{i}", estimated_min=per, priority=priority)
               for i in range(n)])


class TestLoadEval:
    def test_light_plan_green(self):
        r = load_eval.evaluate(_mk_plan(3, weeks=2), DEFAULT_SETTINGS, 0.7)
        assert r.level == "green" and r.probability >= 70

    def test_overload_red(self):
        r = load_eval.evaluate(_mk_plan(60, weeks=1), DEFAULT_SETTINGS, 0.7)
        assert r.level == "red" and r.probability < 40
        assert any("过载" in b for b in r.bottlenecks)

    def test_factors_and_suggestions(self):
        """PRD §11.1：评估输出至少 3 个可解释因子；3 条建议可应用。"""
        r = load_eval.evaluate(_mk_plan(20, weeks=2), DEFAULT_SETTINGS, 0.7)
        assert len(r.factors) >= 3
        assert len(r.suggestions) >= 2
        assert all(s.action for s in r.suggestions)
        extend = [s for s in r.suggestions if s.action["type"] == "extend"]
        assert extend and extend[0].new_probability > r.probability

    def test_completion_rate_lowers_probability(self):
        hi = load_eval.evaluate(_mk_plan(15, weeks=2), DEFAULT_SETTINGS, 0.9)
        lo = load_eval.evaluate(_mk_plan(15, weeks=2), DEFAULT_SETTINGS, 0.4)
        assert hi.probability > lo.probability


# ---------- scheduler ----------

class TestScheduler:
    def test_no_overlap_and_buffer(self):
        slots = scheduler.build_slots(date(2026, 6, 15), date(2026, 6, 21), DEFAULT_SETTINGS, [])
        tasks = [{"id": i, "title": f"t{i}", "estimated_min": 60, "priority": "P1",
                  "preferred_time": "any", "sort_order": i} for i in range(8)]
        instances, unscheduled = scheduler.schedule(tasks, slots)
        assert not unscheduled
        instances.sort(key=lambda x: x["start"])
        for a, b in zip(instances, instances[1:]):
            assert b["start"] >= a["end"]
            if a["end"].date() == b["start"].date() and a["end"].time() != b["start"].time():
                assert (b["start"] - a["end"]).total_seconds() >= scheduler.BUFFER_MIN * 60 \
                    or b["start"].hour != a["end"].hour  # 跨窗口不要求缓冲

    def test_priority_first(self):
        slots = scheduler.build_slots(date(2026, 6, 15), date(2026, 6, 16), DEFAULT_SETTINGS, [])
        tasks = [
            {"id": 1, "title": "p2", "estimated_min": 60, "priority": "P2", "preferred_time": "any", "sort_order": 0},
            {"id": 2, "title": "p0", "estimated_min": 60, "priority": "P0", "preferred_time": "any", "sort_order": 1},
        ]
        instances, _ = scheduler.schedule(tasks, slots)
        first = min(instances, key=lambda x: x["start"])
        assert first["task_id"] == 2

    def test_busy_not_overwritten(self):
        """冲突处理：不覆盖现有日程，向后顺延（PRD §5.4）。"""
        busy_start = datetime(2026, 6, 15, 19, 30)
        busy_end = datetime(2026, 6, 15, 21, 0)
        slots = scheduler.build_slots(date(2026, 6, 15), date(2026, 6, 15),
                                      DEFAULT_SETTINGS, [(busy_start, busy_end)])
        tasks = [{"id": 1, "title": "t", "estimated_min": 30, "priority": "P0",
                  "preferred_time": "any", "sort_order": 0}]
        instances, _ = scheduler.schedule(tasks, slots)
        assert instances and instances[0]["start"] >= busy_end

    def test_long_task_split(self):
        slots = scheduler.build_slots(date(2026, 6, 15), date(2026, 6, 21), DEFAULT_SETTINGS, [])
        tasks = [{"id": 1, "title": "long", "estimated_min": 300, "priority": "P0",
                  "preferred_time": "any", "sort_order": 0}]
        instances, unscheduled = scheduler.schedule(tasks, slots)
        assert not unscheduled and len(instances) >= 2
        assert sum(int((i["end"] - i["start"]).total_seconds() // 60) for i in instances) == 300


# ---------- resource-match ----------

class TestResourceMatch:
    @pytest.fixture(autouse=True)
    def resources(self):
        self.pool = [
            {"id": i + 1, "title": t, "url": "u", "type": "doc", "category": c,
             "tags": tags, "quality_score": 4.5}
            for i, (t, c, tags) in enumerate([
                ("React 官方文档 · Hooks API 参考", "skill", "React,Hooks,前端"),
                ("张宇基础30讲", "exam", "考研,数学"),
                ("帕梅拉全身燃脂", "fitness", "健身,减脂,有氧"),
                ("如何阅读一本书", "reading", "读书方法,阅读"),
            ])]

    def test_react_hooks_match(self):
        hits = resource_match.match("学习 React Hooks 核心用法", ["React"], "skill", self.pool)
        assert hits and hits[0]["title"].startswith("React")
        assert not hits[0]["fallback"]

    def test_fallback_same_category(self):
        hits = resource_match.match("一段完全无关的内容xyz", [], "fitness", self.pool)
        assert hits and all(h["fallback"] for h in hits)
        assert hits[0]["category"] == "fitness"


# ---------- reschedule（含 DB） ----------

class TestReschedule:
    @pytest.fixture(autouse=True)
    def fresh_db(self, tmp_path, monkeypatch):
        monkeypatch.setattr(db, "DATA_DIR", tmp_path)
        monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
        db.init_db()
        yield

    def test_overdue_rescheduled(self):
        now = datetime(2026, 6, 16, 9, 0)
        with db.get_db() as conn:
            conn.execute("INSERT INTO plan (id, user_id, title, category, start_date, end_date, status) "
                         "VALUES (1,1,'p','skill','2026-06-10','2026-07-10','active')")
            conn.execute("INSERT INTO task (id, plan_id, title, estimated_min, priority, preferred_time, status) "
                         "VALUES (1,1,'延期任务',60,'P0','any','scheduled')")
            conn.execute("INSERT INTO task_instance (id, task_id, scheduled_start, scheduled_end, status) "
                         "VALUES (1,1,'2026-06-15 19:30:00','2026-06-15 20:30:00','scheduled')")
        with db.get_db() as conn:
            overdue, new, dropped, unsched = reschedule.plan_reschedule(
                conn, DEFAULT_SETTINGS, "spread3", now)
            assert len(overdue) == 1 and len(new) == 1 and not dropped
            assert new[0]["start"] > now
            reschedule.apply_reschedule(conn, overdue, new, dropped)
        with db.get_db() as conn:
            assert conn.execute("SELECT status FROM task_instance WHERE id=1").fetchone()["status"] == "rescheduled"
            assert conn.execute("SELECT COUNT(*) c FROM task_instance WHERE status='scheduled'").fetchone()["c"] == 1

    def test_drop_p2(self):
        now = datetime(2026, 6, 16, 9, 0)
        with db.get_db() as conn:
            conn.execute("INSERT INTO plan (id, user_id, title, category, start_date, end_date, status) "
                         "VALUES (1,1,'p','skill','2026-06-10','2026-07-10','active')")
            conn.execute("INSERT INTO task (id, plan_id, title, estimated_min, priority, status) "
                         "VALUES (1,1,'可选任务',60,'P2','scheduled')")
            conn.execute("INSERT INTO task_instance (id, task_id, scheduled_start, scheduled_end, status) "
                         "VALUES (1,1,'2026-06-15 19:30:00','2026-06-15 20:30:00','scheduled')")
        with db.get_db() as conn:
            overdue, new, dropped, _ = reschedule.plan_reschedule(conn, DEFAULT_SETTINGS, "drop_p2", now)
            assert len(dropped) == 1 and not new


# ---------- ics ----------

class TestIcs:
    def test_build(self):
        ics = ics_export.build_ics("测试计划", "skill", [{
            "id": 1, "title": "学习任务",
            "start": datetime(2026, 6, 15, 19, 30), "end": datetime(2026, 6, 15, 20, 30),
            "description": "资源：React 文档"}])
        assert "BEGIN:VCALENDAR" in ics and "BEGIN:VEVENT" in ics
        assert "SUMMARY:[PaceFit] 学习任务" in ics
        assert "TRIGGER:-PT10M" in ics  # 开始前 10 分钟提醒
        assert "DTSTART:20260615T193000" in ics


def test_overlapping_availability_does_not_double_book():
    day = date(2026, 6, 15)
    settings = {**DEFAULT_SETTINGS, "weekday_windows": '[["19:00","20:00"],["19:30","20:30"]]'}
    tasks = [{"id": i, "title": str(i), "estimated_min": 40} for i in (1, 2)]
    instances, unscheduled = scheduler.schedule(tasks, scheduler.build_slots(day, day, settings, []))
    assert len(instances) == 2
    assert instances[1]["start"] == instances[0]["end"] + timedelta(minutes=15)
    assert unscheduled == [{"task_id": 2, "title": "2", "remaining_min": 5}]


def test_short_task_fits_an_available_slot():
    day = date(2026, 6, 15)
    tasks = [{"id": 1, "title": "quick review", "estimated_min": 10}]
    instances, unscheduled = scheduler.schedule(tasks, scheduler.build_slots(day, day, DEFAULT_SETTINGS, []))
    assert not unscheduled
    assert len(instances) == 1
    assert instances[0]["end"] - instances[0]["start"] == timedelta(minutes=10)


def test_preview_and_saved_schedule_share_week_constraints(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "preview.db")
    start = date.today() + timedelta(days=7 - date.today().weekday())
    next_week = start + timedelta(days=7)
    plan = ParsedPlan(title="两周 SQL", start_date=start.isoformat(),
                      end_date=(start + timedelta(days=13)).isoformat(), tasks=[
        ParsedTask(title="第2周：实战", children=[ParsedTask(title="实战", estimated_min=360)])
    ]).model_dump()

    with TestClient(app) as client:
        client.post("/api/settings", json={
            "weekday_windows": [["19:00", "20:00"]], "weekend_windows": [],
        }).raise_for_status()
        preview = client.post("/api/evaluate", json={"plan": plan}).raise_for_status().json()["preview"]
        assert not client.get("/api/plans").json()
        assert len(preview["instances"]) == 5
        assert preview["instances"][0]["start"].startswith(next_week.isoformat())
        assert [(gap["week"], gap["remaining_min"]) for gap in preview["unscheduled"]] == [(2, 60)]

        saved = client.post("/api/plans", json={"plan": plan}).raise_for_status().json()
        assert saved["scheduled"] == len(preview["instances"])
        assert saved["first_start"] == preview["instances"][0]["start"].replace("T", " ")
        assert saved["unscheduled"][0]["remaining_min"] == 60
        ics = client.get(f"/api/plans/{saved['plan_id']}/ics").raise_for_status().text
        assert ics.count("BEGIN:VEVENT") == 5
        path = f"/api/plans/{saved['plan_id']}"
        detail = client.get(path).json()
        assert detail["remaining_min"] == 60
        for instance in detail["tasks"][-1]["instances"]:
            client.post(f"/api/instances/{instance['id']}/done", json={}).raise_for_status()
        assert client.get(path).json()["progress"]["done"] == 0
        request = {"expected_end": detail["plan"]["end_date"]}
        preview = client.post(path + "/fill", json=request).raise_for_status().json()
        assert len(preview["instances"]) == 1 and preview["remaining_min"] == 0
        assert client.get(path).json()["remaining_min"] == 60
        applied = client.post(path + "/fill", json={**request, "apply": True}).raise_for_status().json()
        assert preview == applied
        assert client.post(path + "/fill", json={**request, "apply": True}).status_code == 409
        final = client.get(path).json()
        assert final["remaining_min"] == 0 and len(final["tasks"][-1]["instances"]) == 6
        assert final["tasks"][-1]["instances"][0]["id"] == detail["tasks"][-1]["instances"][0]["id"]


# ---------- 种子资源 ----------

def test_calendar_import_ignores_free_time_and_includes_real_conflicts(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "calendar.db")
    monkeypatch.setattr(busy_calendar, "TIMEZONE", ZoneInfo("America/Los_Angeles"))
    monkeypatch.setattr(busy_calendar, "local_now", lambda: datetime(2026, 12, 1, 10))

    calendar = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//PaceFit tests//Calendar fixture//EN
BEGIN:VEVENT
UID:weeknight
DTSTART:20261208T030000Z
DURATION:PT1H
RRULE:FREQ=WEEKLY;COUNT=3
EXDATE:20261215T030000Z
SUMMARY:private event title
END:VEVENT
BEGIN:VEVENT
UID:weeknight
RECURRENCE-ID:20261222T030000Z
DTSTART:20261222T030000Z
STATUS:CANCELLED
END:VEVENT
BEGIN:VEVENT
UID:free
DTSTART:20261208T190000
DTEND:20261208T200000
TRANSP:TRANSPARENT
END:VEVENT
BEGIN:VEVENT
UID:all-day
DTSTART;VALUE=DATE:20261209
END:VEVENT
BEGIN:VEVENT
UID:single
DTSTART;TZID=America/New_York:20261210T220000
DURATION:PT1H
END:VEVENT
BEGIN:VEVENT
UID:following-week
DTSTART;VALUE=DATE:20261214
END:VEVENT
BEGIN:VEVENT
UID:today-overdue-conflict
DTSTART:20261201T190000
DURATION:PT1H
END:VEVENT
END:VCALENDAR
"""
    def plan(title, start, end, minutes):
        return {"plan": ParsedPlan(title=title, start_date=start, end_date=end,
                                   tasks=[ParsedTask(title="SQL", estimated_min=minutes)]).model_dump()}

    with TestClient(app) as client:
        client.post("/api/settings", json={
            "weekday_windows": [["19:00", "20:00"]], "weekend_windows": [],
        }).raise_for_status()
        previous = client.post("/api/plans", json=plan("已有计划", "2026-12-10", "2026-12-10", 60)).json()["plan_id"]
        request = plan("本周学习", "2026-12-07", "2026-12-11", 180)
        stale_token = client.post("/api/evaluate", json=request).json()["preview"]["token"]
        response = client.put("/api/calendar", json={"text": calendar}).raise_for_status().json()
        assert response["calendar"]["busy_count"] == 5
        assert response["timezone"] == "America/Los_Angeles"
        assert b"private event title" not in db.DB_PATH.read_bytes()
        original = client.get(f"/api/plans/{previous}").json()["tasks"][0]["instances"][0]
        assert original["calendar_conflict"] is True
        assert client.post("/api/plans", json={**request, "preview_token": stale_token}).status_code == 409
        preview = client.post("/api/evaluate", json=request).raise_for_status().json()
        assert preview["preview"]["calendar_minutes"] == 120
        assert preview["capacity_min"] == 120
        assert [slot["start"] for slot in preview["preview"]["instances"]] == [
            "2026-12-08T19:00:00", "2026-12-11T19:00:00",
        ]
        outcome = client.post("/api/plans", json={**request, "preview_token": preview["preview"]["token"]}).raise_for_status().json()
        assert outcome["unscheduled"][0]["remaining_min"] == 60
        path = f"/api/plans/{outcome['plan_id']}"
        preview_fill = client.post(path + "/fill", json={"expected_end": "2026-12-11"}).json()
        assert preview_fill["instances"][0]["start"] == "2026-12-15T19:00:00"
        assert client.post(path + "/fill", json={"expected_end": "2026-12-11", "apply": True}).json() == preview_fill
        exported = client.get(path + "/ics").text
        assert "DTSTART:20261216T030000Z" in exported
        assert "private event title" not in exported
        assert client.put("/api/calendar", json={"text": exported}).status_code == 422
        assert client.put("/api/calendar", json={"text": "not an ics"}).status_code == 422
        assert client.get("/api/calendar").json() == response
        with db.get_db() as conn:
            conn.execute("""UPDATE task_instance
                            SET scheduled_start='2026-11-30 19:00:00',
                                scheduled_end='2026-11-30 20:00:00' WHERE id=?""", (original["id"],))
        recovery = client.post("/api/reschedule", json={"strategy": "spread3"}).raise_for_status().json()
        assert recovery["new"][0]["start"] == "2026-12-02 19:00:00"
        assert client.post("/api/reschedule", json={"strategy": "spread3", "apply": True}).json()["applied"]
        client.delete("/api/calendar").raise_for_status()
        assert client.get(f"/api/plans/{previous}").json()["tasks"][0]["instances"][0]["calendar_conflict"] is False


def test_seed_at_least_100():
    assert len(seed_resources.SEED) >= 100
    cats = {r[5] for r in seed_resources.SEED}
    assert cats == {"reading", "skill", "fitness", "exam", "general"}
