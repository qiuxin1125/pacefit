"""plan-parse Skill：非结构化 AI 对话 → 结构化任务树（PRD §5.2）。

双引擎：有 API Key 走 LLM structured output；无 Key / 调用失败走规则引擎。
两条路径输出同一个 ParsedPlan schema，保证下游（评估/排程）无感。
"""
import re
from datetime import date, timedelta
from typing import List, Optional, Tuple

from .. import llm
from ..schemas import ParsedPlan, ParsedTask

# ---------- 来源识别（PRD §5.1：粘贴后立即识别 LLM 来源） ----------

_SOURCE_PATTERNS = [
    ("claude", [r"Claude", r"Human[:：]", r"Assistant[:：]", r"Anthropic"]),
    ("chatgpt", [r"ChatGPT", r"GPT-?[45o]", r"OpenAI", r"You said[:：]"]),
    ("doubao", [r"豆包", r"doubao", r"字节跳动"]),
    ("gemini", [r"Gemini", r"Bard"]),
]


def detect_source(text: str) -> str:
    scores = {}
    for name, pats in _SOURCE_PATTERNS:
        s = sum(len(re.findall(p, text, re.I)) for p in pats)
        if s:
            scores[name] = s
    return max(scores, key=scores.get) if scores else "unknown"


# ---------- 规则引擎 ----------

_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8,
           "九": 9, "十": 10, "十一": 11, "十二": 12}


def _cn_int(s: str) -> int:
    return int(s) if s.isdigit() else _CN_NUM.get(s, 1)


_CATEGORY_KEYWORDS = {
    "exam": ["考研", "考试", "考证", "真题", "备考", "雅思", "托福", "证书", "四六级", "408"],
    "fitness": ["健身", "减脂", "增肌", "跑步", "锻炼", "训练计划", "瑜伽", "体能", "有氧", "力量训练"],
    "reading": ["读完", "读书", "阅读", "书单", "本书", "这本书", "原著"],
    "skill": ["开发", "编程", "前端", "后端", "算法", "代码", "React", "Python", "Vue",
              "JavaScript", "TypeScript", "Transformer", "机器学习", "深度学习", "SQL",
              "Go", "设计", "英语口语", "产品经理"],
}


def _detect_category(text: str) -> str:
    """按关键词命中次数打分取最高，避免「阅读 React 文档」被『阅读』带偏。"""
    low = text.lower()
    scores = {cat: sum(low.count(k.lower()) for k in kws)
              for cat, kws in _CATEGORY_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    if scores[best] > 0:
        return best
    return "skill" if ("学习" in text or "学" in text) else "other"


def _detect_weeks(text: str) -> int:
    """从全文猜计划周期（周数），默认 4 周。

    排除「第N周」「每周」这类局部表达，避免 60 天计划被『第一周』带成 1 周。
    """
    m = re.search(r"(?<![第每])(\d+|[一二三四五六七八九十]+)\s*周", text)
    if m:
        return max(1, min(_cn_int(m.group(1)), 52))
    m = re.search(r"(\d+)\s*天", text)
    if m and int(m.group(1)) >= 7:
        return max(1, min((int(m.group(1)) + 6) // 7, 52))
    m = re.search(r"(\d+)\s*个月", text)
    if m:
        return max(1, min(int(m.group(1)) * 4, 52))
    # 兜底：取「第N周」标题的最大周数
    nums = [_cn_int(a or b) for a, b in re.findall(r"第\s*([一二三四五六七八九十\d]+)\s*周|Week\s*(\d+)", text)]
    return max(nums) if nums else 4


def _extract_minutes(line: str) -> Optional[int]:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:个)?\s*(?:小时|h\b|hr)", line, re.I)
    if m:
        return int(float(m.group(1)) * 60)
    m = re.search(r"(\d+)\s*(?:分钟|min\b)", line, re.I)
    if m:
        return int(m.group(1))
    return None


_DURATION_DEFAULTS = [
    (["读完", "一本书", "整本"], 480),   # PRD：读完一本书 = 8h 兜底
    (["视频", "网课", "课程", "公开课", "教程"], 90),
    (["练习", "刷题", "习题", "题目", "实操", "作业"], 60),
    (["项目", "实战", "搭建", "开发一个", "写一个"], 180),
    (["复习", "回顾", "总结", "笔记"], 60),
    (["跑步", "训练", "健身", "拉伸", "有氧", "力量"], 45),
    (["阅读", "读", "文档", "章节"], 60),
]


def _default_minutes(title: str) -> int:
    for kws, mins in _DURATION_DEFAULTS:
        if any(k in title for k in kws):
            return mins
    return 90


def _detect_priority(line: str) -> str:
    if any(k in line for k in ["必须", "核心", "重点", "关键", "基础", "P0"]):
        return "P0"
    if any(k in line for k in ["可选", "进阶", "加分", "拓展", "选做", "如果有时间", "P2"]):
        return "P2"
    return "P1"


def _detect_time_pref(line: str) -> str:
    if any(k in line for k in ["早上", "早晨", "晨", "早读"]):
        return "morning"
    if any(k in line for k in ["下午"]):
        return "afternoon"
    if any(k in line for k in ["晚上", "晚间", "睡前", "下班后"]):
        return "evening"
    return "any"


_TAG_KEYWORDS = ["React", "Hooks", "JavaScript", "TypeScript", "CSS", "Python",
                 "Transformer", "机器学习", "深度学习", "算法", "数据结构", "LeetCode",
                 "数学", "英语", "政治", "408", "单词", "真题", "跑步", "力量", "有氧",
                 "面试", "产品", "设计", "SQL", "Go", "前端", "后端"]


def _extract_tags(line: str) -> List[str]:
    return [k for k in _TAG_KEYWORDS if k.lower() in line.lower()][:4]


_BULLET_RE = re.compile(
    r"^\s*(?:[-*•·▪]|\d{1,2}[.、)）]|[①②③④⑤⑥⑦⑧⑨⑩]|Day\s*\d+[:：]?|第[一二三四五六七八九十\d]+天[:：]?)\s*(.+)$",
    re.I,
)
_WEEK_RE = re.compile(r"^\s*#{0,4}\s*\**\s*(?:第\s*([一二三四五六七八九十\d]+)\s*周|Week\s*(\d+))(.*)$", re.I)
_NOISE_RE = re.compile(r"^\s*(?:Human|Assistant|User|You said|你|我)\s*[:：]", re.I)


def _clean_title(s: str) -> str:
    s = re.sub(r"[*#`]+", "", s).strip()
    # 去掉括注里的时长/优先级说明，如（2小时）（必须，4小时）（可选）
    s = re.sub(r"[（(][^（）()]*?(?:小时|分钟|h|hr|min|必须|可选|选做|P[012])[^（）()]*[）)]",
               "", s, flags=re.I)
    return s.strip(" -—:：,，。").strip()


_SPEAKER_RE = re.compile(r"^\s*(?:Claude|ChatGPT|GPT|豆包|Gemini|AI|助手|我|你)\s*[:：]\s*(?:好的[，,]?|当然[，,]?)?")


def _find_plan_title(text: str, category: str, weeks: int) -> str:
    # 优先取 Markdown 标题行
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            t = _clean_title(line)
            if 4 <= len(t) <= 40:
                return t
    for line in text.splitlines():
        t = _clean_title(_SPEAKER_RE.sub("", line))
        if 4 <= len(t) <= 40 and ("计划" in t or "plan" in t.lower()):
            return t
    # 退而求其次：第一条含“学/考/读/健身”的短句
    for line in text.splitlines():
        t = _clean_title(line)
        if 4 <= len(t) <= 30 and any(k in t for k in ["学", "考", "读", "健身", "减脂"]):
            return t
    names = {"reading": "读书计划", "skill": "技能学习计划", "fitness": "健身计划",
             "exam": "备考计划", "other": "学习计划"}
    return f"{weeks}周{names[category]}"


def _rule_parse(text: str, today: date) -> ParsedPlan:
    source = detect_source(text)
    category = _detect_category(text)
    weeks = _detect_weeks(text)
    title = _find_plan_title(text, category, weeks)

    roots: List[ParsedTask] = []
    current_week: Optional[ParsedTask] = None

    for raw in text.splitlines():
        if not raw.strip() or _NOISE_RE.match(raw):
            continue
        wm = _WEEK_RE.match(raw)
        if wm:
            n = _cn_int(wm.group(1) or wm.group(2))
            label = _clean_title(wm.group(3) or "")
            current_week = ParsedTask(
                title=f"第{n}周" + (f"：{label}" if label else ""),
                estimated_min=0, priority="P1", tags=[],
            )
            roots.append(current_week)
            continue
        bm = _BULLET_RE.match(raw)
        if not bm:
            continue
        body = _clean_title(bm.group(1))
        if len(body) < 2 or len(body) > 80:
            continue
        minutes = _extract_minutes(raw)
        task = ParsedTask(
            title=body,
            estimated_min=minutes or _default_minutes(body),
            duration_source="source" if minutes else "estimate",
            priority=_detect_priority(raw),
            preferred_time=_detect_time_pref(raw),
            tags=_extract_tags(raw),
        )
        if current_week is not None:
            current_week.children.append(task)
        else:
            roots.append(task)

    # 模糊表达兜底（PRD §5.2 ③）：完全解析不出任务时按通用三段式拆解
    roots = [r for r in roots if r.children or r.estimated_min > 0]
    leaf_count = sum(len(r.children) if r.children else 1 for r in roots)
    if leaf_count == 0:
        goal = title.replace("计划", "").strip() or "目标主题"
        roots = [
            ParsedTask(title=f"{goal}：基础概念与入门材料", estimated_min=120, priority="P0",
                       tags=_extract_tags(text)),
            ParsedTask(title=f"{goal}：核心内容系统学习", estimated_min=240, priority="P0",
                       tags=_extract_tags(text)),
            ParsedTask(title=f"{goal}：动手练习与实战", estimated_min=180, priority="P1"),
            ParsedTask(title=f"{goal}：复盘总结与查漏补缺", estimated_min=60, priority="P1"),
        ]

    return ParsedPlan(
        title=title, category=category, source_llm=source,
        goal_desc=text.strip().splitlines()[0][:100] if text.strip() else "",
        start_date=today.isoformat(),
        end_date=(today + timedelta(days=weeks * 7 - 1)).isoformat(),
        tasks=roots, parse_engine="rule",
    )


# ---------- LLM 引擎 ----------

_SYSTEM = """你是 PaceFit 的计划解析引擎。把用户粘贴的 AI 对话解析成结构化学习计划，只输出 JSON：
{"title":str,"category":"reading|skill|fitness|exam|other","goal_desc":str,
 "weeks":int,
 "tasks":[{"title":str,"estimated_min":int,"priority":"P0|P1|P2",
   "preferred_time":"morning|afternoon|evening|any","tags":[str],
   "children":[同结构,最多再嵌套2层]}]}
规则：模糊任务拆成可执行子任务；时长缺失按经验估（读完一本书=480 分钟）；
最多 3 级嵌套；任务总数 5-40 个；只输出 JSON 不要解释。"""


def _llm_parse(text: str, today: date) -> Optional[ParsedPlan]:
    data = llm.chat_json(_SYSTEM, text[:30000])
    if not data or not data.get("tasks"):
        return None
    try:
        weeks = max(1, min(int(data.get("weeks", 4)), 52))
        plan = ParsedPlan(
            title=str(data.get("title", "学习计划"))[:60],
            category=data.get("category", "other"),
            goal_desc=str(data.get("goal_desc", ""))[:200],
            source_llm=detect_source(text),
            start_date=today.isoformat(),
            end_date=(today + timedelta(days=weeks * 7 - 1)).isoformat(),
            tasks=[ParsedTask(**t) for t in data["tasks"]],
            parse_engine=llm.available_engine(),
        )
        if plan.category not in ("reading", "skill", "fitness", "exam", "other"):
            plan.category = "other"
        return plan
    except Exception:
        return None


def parse(text: str, today: Optional[date] = None) -> ParsedPlan:
    today = today or date.today()
    if llm.available_engine() != "rule":
        plan = _llm_parse(text, today)
        if plan:
            return plan
    return _rule_parse(text, today)
