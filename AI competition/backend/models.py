"""Data contracts without application startup or private repository reads."""
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Evidence(BaseModel):
    id: str
    term: str
    course: str
    course_code: str = ""
    language: str
    emi: str

    @model_validator(mode="after")
    def read_legacy_code(self):
        if not self.course_code:
            match = re.search(r"(?<!\w)([A-Za-z]+[0-9][A-Za-z0-9_-]*)(?!\w)", self.course)
            if match:
                self.course_code = match.group(1)
        return self


FactKey = Literal["same_course", "english", "formal", "same_formal", "unknown_emi", "all_records"]
FACT_LABELS: dict[FactKey, str] = {
    "same_course": "本課授課紀錄", "english": "英語授課紀錄", "formal": "正式 EMI 紀錄",
    "all_records": "授課紀錄", "same_formal": "本課正式 EMI 紀錄", "unknown_emi": "EMI 註記未知的紀錄",
}


class Candidate(BaseModel):
    id: str
    name: str
    scores: dict[str, float]
    evidence: list[Evidence]
    facts: dict[FactKey, list[str]] = Field(default_factory=dict)


class CourseCase(BaseModel):
    course_code: str
    version: str
    candidates: list[Candidate]
    candidate_pool_complete: bool = False
