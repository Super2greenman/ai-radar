import secrets
from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from app.agent.translation import translate_to_chinese
from app.config import cfg
from app.db import ALL, OWNER
from app.models import Item, Match, Report, Run, Source, Topic, TopicSource, User
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer
from openai import APITimeoutError, OpenAIError
from sqlalchemy import select

buckets = defaultdict(deque)
lock = Lock()


def require_user(request: Request, token=Depends(HTTPBearer(auto_error=False))):
    with lock:
        bucket = buckets[request.client.host if request.client else "local"]
        t = monotonic()
        while bucket and bucket[0] < t - 60:
            bucket.popleft()
        if len(bucket) >= 240:
            raise HTTPException(429, "操作频繁，请稍后再试")
        bucket.append(t)
    key = cfg.app_secret.get_secret_value()
    if len(key) < 24:
        raise HTTPException(503, "请先初始化 APP_SECRET（至少 24 位）")
    if not token or not secrets.compare_digest(
        token.credentials.encode(), key.encode()
    ):
        raise HTTPException(401, "请检查访问令牌")
    return OWNER


def visible():
    return select(Topic.id).where(Topic.owner_id == OWNER, Topic.deleted.is_(False))


def owned(s, model, identity):
    q = select(model).where(model.id == identity)
    if model == Topic:
        q = q.where(Topic.id.in_(visible()), Topic.id != ALL)
    elif model == Source:
        q = q.where(Source.owner_id == OWNER)
    elif model == Item:
        q = q.join(Match, Item.id == Match.item_id).where(Match.topic_id.in_(visible()))
    elif model in (Report, Run):
        q = q.where(model.topic_id.in_(visible()))
    else:
        raise ValueError()
    obj = s.scalar(q)
    if not obj:
        raise HTTPException(404, "资源不存在")
    return obj


def fields(obj, names):
    return {k: getattr(obj, k) for k in names.split()}


def translate_article(s, source_text):
    if not source_text:
        raise HTTPException(422, "这条资讯没有需要翻译的内容")
    if not cfg.ready or not s.get(User, OWNER).allow_ai:
        raise HTTPException(503, "请在系统设置中启用对话模型后翻译")
    s.close()
    try:
        return translate_to_chinese(source_text)
    except APITimeoutError:
        raise HTTPException(504, "翻译超时，请稍后重试") from None
    except (OpenAIError, ValueError, TypeError):
        raise HTTPException(502, "翻译暂时不可用，请稍后重试") from None


def topic_data(s, t):
    return dict(
        **fields(t, "id name goal keywords exclude_words schedule timezone enabled"),
        frequency=t.preferences.get("frequency", "daily"),
        source_ids=list(
            s.scalars(select(TopicSource.source_id).where(TopicSource.topic_id == t.id))
        ),
    )
