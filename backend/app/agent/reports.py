import re
from typing import Annotated, Literal

from app.agent.tools import authorized
from app.db import OWNER
from app.models import Citation, Report, User, now
from app.retrieval.encoder import version
from app.schemas import Strict
from pydantic import Field
from sqlalchemy import select


class Claim(Strict):
    kind: Literal["事实", "影响分析", "历史变化", "建议关注", "冲突"]
    text: str = Field(min_length=1, max_length=600)
    citations: list[Annotated[str, Field(pattern=r"^E[0-9]+$")]] = Field(
        min_length=1, max_length=6
    )
    quote: str = Field(
        min_length=2,
        max_length=400,
        description="Exact verbatim excerpt from first cited passage.",
    )


class submit_fact(Strict):
    """Submit one concise fact in Chinese. Pick one evidence ID. Copy the exact title as quote."""

    evidence_id: str = Field(pattern=r"^E[0-9]+$")
    quote: str = Field(min_length=2, max_length=400)
    fact: str = Field(min_length=2, max_length=120)


class submit_report(Strict):
    """Submit grounded claims with exact quotes. No links or inline markers."""

    claims: list[Claim] = Field(min_length=1, max_length=16)


def unsafe(text):
    return re.search(
        r"(?:https?[:：]|www\.|\[|\]|<|>|[\r\n]|(?:[a-z0-9-]+\.)+(?:com|org|io|net|cn|ai)\b)",
        text,
        re.I,
    )


def validate(st, allowed):
    report = submit_report.model_validate(st["draft"])
    if not any(c.kind == "事实" for c in report.claims):
        raise ValueError("缺少事实")
    for c in report.claims:
        if unsafe(c.text) or any(k not in allowed for k in c.citations):
            raise ValueError("引用或文本格式错误")
        docs = [allowed[k] for k in c.citations]
        scopes = {d["scope"] for d in docs}
        if scopes != ({"baseline", "current"} if c.kind == "历史变化" else {"current"}):
            raise ValueError("时间范围不符")
        if c.kind == "事实" and len(c.citations) != 1:
            raise ValueError("一条事实只能引用一个证据，请拆分")
        if c.quote not in docs[0]["text"]:
            raise ValueError("原文不匹配")
        if c.kind == "冲突" and len(set(d["url"] for d in docs)) < 2:
            raise ValueError("冲突需引用两份独立页面")
        for num in re.findall(r"\d+(?:\.\d+)*", c.text):
            if not any(
                re.search(
                    r"(?<![0-9])" + re.escape(num) + r"(?![0-9])",
                    d["text"] + " " + d["date"],
                )
                for d in docs
            ):
                raise ValueError("数据无依据")
    return report.model_dump()["claims"]


def plain(t):
    return re.sub(r"([\\\[\]*_\x60<>|#!~])", r"\\\1", " ".join(str(t).split()))


def compose(st, topic, allowed):
    ai = st.get("valid", False)
    claims = validate(st, allowed) if ai else []
    keys = (
        list(dict.fromkeys(k for c in claims for k in c["citations"]))
        if ai
        else [k for k, v in allowed.items() if v["scope"] == "current"]
    )
    docs = {k: allowed[k] for k in keys}
    generated = now().isoformat(timespec="seconds") + "Z"
    gaps = [g for g in st["gaps"] + st["errors"] if not unsafe(g)]
    if not ai:
        gaps.append("非 AI 摘录，未生成推断或建议")
    if version() == "text-only":
        gaps.append("向量模型不可用，仅按重要性排列")
    if not any(c["kind"] == "历史变化" for c in claims):
        gaps.append("历史基线不足或未对比")
    status = (
        "succeeded"
        if ai and not st["errors"] and not st["gaps"] and st.get("sufficient")
        else "partial"
    )
    title = (
        topic.name
        + " · "
        + ("情报日报" if st["trigger"] == "scheduled" else "专题报告")
    )
    result = dict(
        title=title,
        mode="AI 分析" if ai else "非 AI 摘录",
        generated=generated,
        claims=claims,
        evidence=docs,
        gaps=list(dict.fromkeys(gaps)),
        conflicts=bool(st.get("conflicts")),
        usage=st["usage"],
    )
    lines = [
        "# " + plain(title),
        "",
        f"主题：{plain(topic.name)}",
        f"覆盖时间（UTC）：{' 至 '.join(st['time_range'])}",
        f"生成：{generated} · {status} · {result['mode']}",
        "",
        "## 摘要",
    ]
    if not docs:
        lines += ["暂无符合条件的新情报。仅限已检索范围。"]
    else:
        lines += [
            f"引用 {len(docs)} 个证据片段，来自 {len(set(d['url'] for d in docs.values()))} 个页面。来源独立性未经确认。"
        ]
    if not ai and docs:
        lines += ["", "## 重要事件 · 来源摘录"]
        for k, d in docs.items():
            lines += [f"- {plain(d['title'])} [{k}]"]
    for category in ["事实", "影响分析", "历史变化", "建议关注", "冲突"]:
        group = [c for c in claims if c["kind"] == category]
        if group:
            lines += ["", "## " + category]
            lines += [
                f"- {plain(c['text'])} " + " ".join(f"[{k}]" for k in c["citations"])
                for c in group
            ]
    lines += ["", "## 证据不足与冲突"] + ["- " + plain(x) for x in result["gaps"]]
    if result["conflicts"]:
        lines.append("- 发现疑似冲突，需进一步核实。")
    else:
        lines.append("- 尚未独立核验，不排除来源间存在冲突。")
    lines += ["", "## 来源清单"]
    for k, d in docs.items():
        url = (
            d["url"]
            .replace("(", "%28")
            .replace(")", "%29")
            .replace("<", "%3C")
            .replace(">", "%3E")
        )
        lines += [
            f"- [{k}] [{plain(d['title'])}]({url}) · {d['date']} · {plain(d['trust'])}"
            + (" · 历史基线" if d["scope"] == "baseline" else ""),
            "  > " + plain(d["text"][:240]),
        ]
    return result, "\n\n".join(line for line in lines if line), status


def save_report(s, st, topic):
    old = s.scalar(select(Report).filter_by(run_id=st["run_id"]))
    if old:
        return old
    allowed = authorized(s, st)
    if st.get("trigger") == "news":
        from app.agent.news import bulletin

        user = s.get(User, OWNER)
        result, markdown, status = bulletin(
            st, allowed, allow_ai=bool(user and user.allow_ai)
        )
    else:
        result, markdown, status = compose(st, topic, allowed)
    obj = Report(
        run_id=st["run_id"],
        topic_id=topic.id,
        structured_content=result,
        markdown=markdown,
        coverage_range=st["time_range"],
        status=status,
    )
    s.add(obj)
    s.flush()
    for key, d in result["evidence"].items():
        s.add(Citation(report_id=obj.id, chunk_id=d["chunk_id"], citation_key=key))
    return obj
