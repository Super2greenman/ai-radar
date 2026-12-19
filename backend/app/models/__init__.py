from datetime import datetime, timezone
from uuid import uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import mapped_column as col


def uid():
    return uuid4().hex


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    id = col(String(32), primary_key=True, default=uid)
    created_at = col(DateTime, default=now, nullable=False)
    updated_at = col(DateTime, default=now, onupdate=now, nullable=False)


def fk(table, optional=False):
    return col(String(32), ForeignKey(table + ".id"), nullable=optional, index=True)


class User(Base):
    __tablename__ = "users"
    timezone = col(String, nullable=False)
    allow_ai = col(Boolean, default=True, nullable=False)


class Topic(Base):
    __tablename__ = "topics"
    owner_id = fk("users")
    name = col(String, nullable=False)
    goal = col(Text, default="")
    keywords = col(JSON, default=list)
    exclude_words = col(JSON, default=list)
    schedule = col(String, default="08:00")
    timezone = col(String, nullable=False)
    enabled = col(Boolean, default=True)
    preferences = col(JSON, default=dict)
    deleted = col(Boolean, default=False)


class Source(Base):
    __tablename__ = "sources"
    owner_id = fk("users")
    kind = col(String, nullable=False)
    target = col(Text, nullable=False)
    name = col(String, nullable=False)
    health = col(String, default="未检查")
    checked_at = col(DateTime)
    last_collected_at = col(DateTime)
    cursor = col(JSON, default=dict)
    __table_args__ = (UniqueConstraint("owner_id", "kind", "target"),)


class TopicSource(Base):
    __tablename__ = "topic_sources"
    topic_id = fk("topics")
    source_id = fk("sources")
    __table_args__ = (UniqueConstraint("topic_id", "source_id"),)


class Item(Base):
    __tablename__ = "items"
    source_id = fk("sources")
    external_id = col(String, nullable=False)
    canonical_url = col(Text, index=True, nullable=False)
    title = col(Text, nullable=False)
    author = col(Text)
    published_at = col(DateTime, index=True)
    fetched_at = col(DateTime, default=now)
    language = col(String)
    content = col(Text)
    content_hash = col(String, index=True)
    meta = col("metadata", JSON, default=dict)
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)


class Version(Base):
    __tablename__ = "item_versions"
    item_id = fk("items")
    content_hash = col(String, index=True)
    snapshot = col(JSON, nullable=False)
    observed_at = col(DateTime, default=now)


class Match(Base):
    __tablename__ = "topic_items"
    topic_id = fk("topics")
    item_id = fk("items")
    score = col(Float, index=True)
    reasons = col(JSON)
    __table_args__ = (UniqueConstraint("topic_id", "item_id"),)


class Chunk(Base):
    __tablename__ = "chunks"
    item_version_id = fk("item_versions")
    text = col(Text, nullable=False)
    embedding = col(JSON().with_variant(Vector(), "postgresql"), nullable=True)
    embedding_version = col(String, index=True)
    meta = col("metadata", JSON)


class Run(Base):
    __tablename__ = "runs"
    topic_id = fk("topics")
    trigger = col(String, nullable=False)
    status = col(String, default="queued", index=True)
    attempt = col(Integer, default=0)
    progress = col(JSON, default=list)
    params = col(JSON, default=dict)
    error = col(Text)
    started_at = col(DateTime)
    finished_at = col(DateTime)
    idempotency_key = col(String, unique=True, default=uid)
    lease = col(String, unique=True)
    heartbeat = col(DateTime)


class Report(Base):
    __tablename__ = "reports"
    run_id = col(String(32), ForeignKey("runs.id"), unique=True, nullable=False)
    topic_id = fk("topics")
    structured_content = col(JSON)
    markdown = col(Text)
    coverage_range = col(JSON)
    status = col(String)


class Citation(Base):
    __tablename__ = "report_evidence"
    report_id = fk("reports")
    chunk_id = fk("chunks")
    citation_key = col(String)
    __table_args__ = (UniqueConstraint("report_id", "citation_key"),)


class Feedback(Base):
    __tablename__ = "feedback"
    user_id = fk("users")
    item_id = fk("items")
    action = col(String)
    reason = col(Text)
    __table_args__ = (UniqueConstraint("user_id", "item_id"),)
