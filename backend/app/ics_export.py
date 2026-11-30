"""日历事件导出（PRD §5.4 授权失败兜底：生成 .ics 文件供下载）。

事件结构按 PRD：标题 [PaceFit] 任务名 / 描述含资源链接 / 开始前 10 分钟提醒 /
颜色按分类（ICS 用 CATEGORIES 字段承载）。
"""
from datetime import datetime, timezone
from hashlib import sha256
from typing import List

_CATEGORY_LABEL = {"reading": "读书/蓝", "skill": "技能/绿", "fitness": "锻炼/橙",
                   "exam": "考试/红", "other": "其他"}


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y%m%dT%H%M%S")


def _event_time(dt: datetime) -> str:
    return _fmt(dt.astimezone(timezone.utc)) + "Z" if dt.tzinfo else _fmt(dt)


def _escape(s: str) -> str:
    clean = s.replace("\r\n", "\n").replace("\r", "\n")
    return clean.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def _fold(line: str) -> str:
    """折叠长行，续行以空格开始，并避免拆开 UTF-8 字符。"""
    parts, current, size = [], [], 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            parts.append("".join(current))
            current, size = [" "], 1
        current.append(char)
        size += width
    parts.append("".join(current))
    return "\r\n".join(parts)


def build_ics(plan_title: str, category: str, events: List[dict]) -> str:
    """events: [{id, title, start, end, description}]"""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//PaceFit//Learning Plan Engine//CN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape('PaceFit · ' + plan_title)}",
    ]
    stamp = _fmt(datetime.now(timezone.utc)) + "Z"
    for ev in events:
        identity = f"{ev.get('uid_scope', plan_title)}|{ev['id']}|{ev['start'].isoformat()}"
        uid = sha256(identity.encode("utf-8")).hexdigest()[:24]
        lines += [
            "BEGIN:VEVENT",
            f"UID:pacefit-{uid}@pacefit.local",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_event_time(ev['start'])}",
            f"DTEND:{_event_time(ev['end'])}",
            f"SUMMARY:{_escape('[PaceFit] ' + ev['title'])}",
            f"DESCRIPTION:{_escape(ev.get('description', ''))}",
            f"CATEGORIES:{_escape(_CATEGORY_LABEL.get(category, '其他'))}",
            "BEGIN:VALARM",
            "TRIGGER:-PT10M",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_escape(ev['title'] + ' 即将开始')}",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
