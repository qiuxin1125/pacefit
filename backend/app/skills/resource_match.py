"""resource-match Skill：任务文本 → TopN 精品资源（PRD §5.5）。

MVP 用确定性关键词/标签打分（零依赖、零运维），接口与向量检索版一致，
后续可平滑替换为 Chroma 向量召回（见 ADR-004）。
"""
import re
from typing import List

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#.]{1,}")

# 几乎所有任务都会撞上的泛化标签，只给低权重，避免“练习”把 SQL 题库推给 React 任务
_GENERIC_TAGS = {"练习", "入门", "教程", "视频", "书", "工具", "课程", "免费", "通用", "App"}


def _terms(text: str) -> set:
    """提取英文词 + 原文小写串（中文靠子串匹配）。"""
    return {w.lower() for w in _WORD_RE.findall(text)}


def score_resource(task_text: str, task_tags: List[str], plan_category: str,
                   res: dict) -> float:
    """返回匹配分；内容（标签/标题）零命中时直接 0，分类与质量分只做加权不背书。"""
    text_l = task_text.lower()
    content = 0.0
    res_tags = [t.strip() for t in (res.get("tags") or "").split(",") if t.strip()]
    for tag in res_tags:
        tl = tag.lower()
        if tl and (tl in text_l or any(tl == t.lower() or tl in t.lower() for t in task_tags)):
            content += 0.5 if tag in _GENERIC_TAGS else 3.0
    # 标题英文词重合
    overlap = _terms(res.get("title") or "") & _terms(task_text)
    content += 2.0 * len(overlap)
    # 标题中文关键片段出现在任务文本里
    for chunk in re.split(r"[\s（）()【】:：，,。·\-—/|]+", res.get("title") or ""):
        if (len(chunk) >= 2 and not _WORD_RE.fullmatch(chunk)
                and chunk not in _GENERIC_TAGS and chunk.lower() in text_l):
            content += 2.0
    if content < 2.0:  # 只有泛化标签命中不算数
        return 0.0
    bonus = (1.0 if res.get("category") == plan_category else 0.0)
    return content + bonus + float(res.get("quality_score") or 0) * 0.1


def match(task_text: str, task_tags: List[str], plan_category: str,
          resources: List[dict], top_n: int = 5) -> List[dict]:
    scored = []
    for res in resources:
        s = score_resource(task_text, task_tags, plan_category, res)
        if s > 0:
            scored.append((s, res))
    scored.sort(key=lambda x: -x[0])
    hits = [dict(r, match_score=round(s, 1), fallback=False) for s, r in scored[:top_n]]
    if hits:
        return hits
    # 无命中时按同分类高质量兜底，UI 标记为「同类推荐」
    same_cat = sorted([r for r in resources if r.get("category") == plan_category],
                      key=lambda r: -(r.get("quality_score") or 0))[:3]
    return [dict(r, match_score=0, fallback=True) for r in same_cat]
