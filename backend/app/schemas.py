"""Pydantic 共享 schema（PRD §6.2 决策1：structured output 的结构契约）。"""
from typing import List, Optional
from pydantic import BaseModel, Field


class ParsedTask(BaseModel):
    title: str
    description: str = ""
    estimated_min: int = 90
    duration_source: str = "unknown"
    priority: str = "P1"            # P0 | P1 | P2
    preferred_time: str = "any"     # morning | afternoon | evening | any
    tags: List[str] = Field(default_factory=list)
    children: List["ParsedTask"] = Field(default_factory=list)


class ParsedPlan(BaseModel):
    title: str
    category: str = "other"         # reading | skill | fitness | exam | other
    goal_desc: str = ""
    source_llm: str = "unknown"
    start_date: str                 # YYYY-MM-DD
    end_date: str
    tasks: List[ParsedTask] = Field(default_factory=list)
    parse_engine: str = "rule"      # 'claude' | 'doubao' | 'rule'


class ParseRequest(BaseModel):
    text: str = Field(max_length=30000)

class CalendarImportRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000000)


class EvalRequest(BaseModel):
    plan: ParsedPlan


class FeasibilityFactor(BaseModel):
    name: str
    value: str
    detail: str


class Suggestion(BaseModel):
    id: str
    title: str
    detail: str
    new_probability: int
    action: dict = Field(default_factory=dict)   # 前端一键应用的 payload


class FeasibilityReport(BaseModel):
    probability: int                # 0-100
    level: str                      # 'green' | 'yellow' | 'red'
    summary: str
    factors: List[FeasibilityFactor]
    bottlenecks: List[str]
    suggestions: List[Suggestion]
    total_task_min: int
    capacity_min: int
    effective_capacity_min: int


class ConfirmPlanRequest(BaseModel):
    plan: ParsedPlan
    feasibility_score: Optional[float] = None
    preview_token: Optional[str] = None


class ResourceSubmit(BaseModel):
    title: str = ""
    url: str
    type: str = "doc"
    category: str = "general"
    tags: str = ""
    note: str = ""


class RescheduleRequest(BaseModel):
    strategy: str = "spread3"   # spread3 | weekend | pushback | drop_p2
    apply: bool = False


class InstanceAction(BaseModel):
    actual_min: Optional[int] = None
    feedback: str = ""


class FillRequest(BaseModel):
    expected_end: str
    apply: bool = False
