from app.config import cfg
from app.models import Source, Topic, TopicSource, User
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

sqlite = cfg.database_url.startswith("sqlite")
engine = create_engine(
    cfg.database_url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False, "timeout": 20} if sqlite else {},
)
if sqlite:

    @event.listens_for(engine, "connect")
    def pragmas(conn, _):
        conn.execute("pragma foreign_keys=on")
        conn.execute("pragma journal_mode=wal")


Session = sessionmaker(engine, expire_on_commit=False)
OWNER = "personal"
ALL = "all"


def all_scope(s):
    """Stable FK for cross-topic runs. Never copy membership into this row."""
    from sqlalchemy.exc import IntegrityError

    scope = s.get(Topic, ALL)
    if not scope:
        scope = Topic(
            id=ALL,
            owner_id=OWNER,
            name="全部主题",
            timezone=cfg.app_timezone,
            goal="综合当前用户所有主题的已归档证据",
            enabled=False,
            preferences={"frequency": "manual", "bulletin": True},
        )
        s.add(scope)
        try:
            s.commit()
        except IntegrityError:
            s.rollback()
            scope = s.get(Topic, ALL)
    if not scope or scope.owner_id != OWNER or scope.deleted:
        raise PermissionError()
    return scope


def session():
    with Session() as s:
        yield s


def seed():
    with Session() as s:
        if s.get(User, OWNER):
            return
        s.add(User(id=OWNER, timezone=cfg.app_timezone))
        s.flush()
        for name, kind, target in [
            ("Agent / RAG / MCP", "github", "langchain-ai/langgraph"),
            ("开源模型与工具", "github", "huggingface/transformers"),
            ("AI 工程实践", "rss", "https://openai.com/news/rss.xml"),
            ("研究论文", "arxiv", "cat:cs.AI"),
        ]:
            t = Topic(
                owner_id=OWNER,
                name=name,
                goal="跟踪" + name + "的重要更新",
                timezone=cfg.app_timezone,
                enabled=False,
            )
            src = Source(owner_id=OWNER, name=target, kind=kind, target=target)
            s.add_all([t, src])
            s.flush()
            s.add(TopicSource(topic_id=t.id, source_id=src.id))
        s.commit()
