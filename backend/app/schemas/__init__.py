import re
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import cfg
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Name = Annotated[str, Field(min_length=1, max_length=100)]


class TopicForm(Strict):
    name: Name
    goal: str = Field("", max_length=1000)
    keywords: list[Name] = Field(default_factory=list, max_length=50)
    exclude_words: list[Name] = Field(default_factory=list, max_length=50)
    source_ids: list[Name] = Field(default_factory=list, max_length=30)
    enabled: bool = True
    timezone: str = cfg.app_timezone
    schedule: str = Field("08:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    frequency: Literal["daily", "hourly", "manual"] = "daily"

    @field_validator("timezone")
    @classmethod
    def validate_zone(cls, v):
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("无效时区")
        return v


class SourceForm(Strict):
    name: Name
    kind: Literal["github", "rss", "arxiv", "url"]
    target: str = Field(min_length=1, max_length=1800)

    @model_validator(mode="after")
    def check(self):
        if self.kind == "github" and not re.fullmatch(
            r"[\w-]+/[\w.-]+", self.target, re.ASCII
        ):
            raise ValueError("仓库格式应为 owner/repo")
        if self.kind == "arxiv" and len(self.target) > 250:
            raise ValueError("检索式过长")
        if self.kind in ("rss", "url"):
            from app.ingestion.http import validate_url

            validate_url(self.target, resolve=False)
        return self


class Reaction(Strict):
    action: Literal["favorite", "ignore", "clear"]
    reason: str = Field("", max_length=300)


class Ask(Strict):
    intent: Literal["auto", "news", "topic"] = "auto"
    topic_id: Name = "all"
    query: str = Field(min_length=1, max_length=1500)
    days: int = Field(7, ge=1, le=3650)
    top_k: int = Field(8, ge=1, le=25)
    report_id: Name | None = None


class NewsAsk(Strict):
    query: str = Field("最近有哪些热门 AI 资讯？", min_length=1, max_length=1500)
    days: int = Field(7, ge=1, le=90)
    top_k: int = Field(6, ge=1, le=10)


class Privacy(Strict):
    allow_ai: bool
