"""Lightweight, deterministic RAG retriever over BizMind's FAQ & module knowledge base."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

KB_PATH = Path(__file__).with_name("bizmind_faq_kb.md")

ROLE_ALIASES = {"owner", "manager", "analyst"}


@dataclass(frozen=True)
class FaqRouteAction:
    label: str
    path: str
    description: str


@dataclass(frozen=True)
class FaqSection:
    section_id: str
    title: str
    roles: frozenset[str]
    routes: tuple[FaqRouteAction, ...]
    keywords: tuple[str, ...]
    content: str


_STOPWORDS = frozenset(
    {
        "the",
        "is",
        "are",
        "a",
        "an",
        "to",
        "of",
        "in",
        "for",
        "and",
        "or",
        "on",
        "with",
        "my",
        "our",
        "your",
        "i",
        "me",
        "we",
        "how",
        "what",
        "which",
        "why",
        "where",
        "when",
        "can",
        "do",
        "does",
        "this",
        "that",
        "it",
        "from",
        "about",
        "please",
        "tell",
        "show",
    }
)


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{2,}", text.casefold())
        if tok not in _STOPWORDS
    }


def _parse_routes(raw_routes: str) -> tuple[FaqRouteAction, ...]:
    actions: list[FaqRouteAction] = []
    for chunk in raw_routes.split(";"):
        parts = [p.strip() for p in chunk.split("|")]
        if len(parts) >= 2 and parts[0].startswith("/"):
            path = parts[0]
            label = parts[1]
            desc = parts[2] if len(parts) >= 3 else ""
            actions.append(FaqRouteAction(label=label, path=path, description=desc))
    return tuple(actions)


@lru_cache(maxsize=1)
def load_faq_sections() -> tuple[FaqSection, ...]:
    if not KB_PATH.exists():
        return ()
    raw = KB_PATH.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^## Section:\s*", raw)
    sections: list[FaqSection] = []
    for block in blocks[1:]:
        lines = block.splitlines()
        section_id = lines[0].strip()
        title = section_id
        roles: set[str] = set(ROLE_ALIASES)
        routes: tuple[FaqRouteAction, ...] = ()
        keywords: tuple[str, ...] = ()
        content_lines: list[str] = []
        in_content = False

        for line in lines[1:]:
            if in_content:
                content_lines.append(line)
                continue
            stripped = line.strip()
            if stripped.startswith("- Title:"):
                title = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("- Roles:"):
                parsed_roles = {
                    r.strip().casefold()
                    for r in stripped.split(":", 1)[1].split(",")
                    if r.strip().casefold() in ROLE_ALIASES
                }
                if parsed_roles:
                    roles = parsed_roles
            elif stripped.startswith("- Routes:"):
                routes = _parse_routes(stripped.split(":", 1)[1])
            elif stripped.startswith("- Keywords:"):
                keywords = tuple(
                    k.strip().casefold()
                    for k in stripped.split(":", 1)[1].split(",")
                    if k.strip()
                )
            elif stripped.startswith("- Content:"):
                in_content = True

        sections.append(
            FaqSection(
                section_id=section_id,
                title=title,
                roles=frozenset(roles),
                routes=routes,
                keywords=keywords,
                content="\n".join(ln.strip() for ln in content_lines if ln.strip()),
            )
        )
    return tuple(sections)


def _is_route_allowed_for_role(path: str, role: str) -> bool:
    norm_role = role.strip().casefold()
    if norm_role == "owner":
        return True
    owner_only = ("/restaurants", "/users", "/settings")
    if any(path == p or path.startswith(f"{p}/") for p in owner_only):
        return False
    if norm_role == "analyst" and (path == "/data" or path.startswith("/data/")):
        return False
    return True


def retrieve_faq_context(
    question: str,
    *,
    role: str = "owner",
    current_page: str | None = None,
    top_k: int = 3,
) -> dict[str, Any]:
    """Return top-K role-filtered FAQ passages and executable UI redirect links."""
    sections = load_faq_sections()
    norm_role = role.strip().casefold()
    q_lower = question.casefold()
    q_tokens = _tokenize(question)
    page_lower = (current_page or "").casefold()

    scored: list[tuple[float, FaqSection]] = []
    for sec in sections:
        if norm_role not in sec.roles:
            continue
        score = 0.0
        for kw in sec.keywords:
            if kw in q_lower:
                score += 4.0 if " " in kw else 2.5
            else:
                kw_toks = _tokenize(kw)
                score += 1.2 * len(q_tokens & kw_toks)
        title_toks = _tokenize(sec.title)
        body_toks = _tokenize(sec.content)
        score += 1.5 * len(q_tokens & title_toks)
        score += 0.5 * len(q_tokens & body_toks)
        if page_lower and any(tok in page_lower for tok in _tokenize(sec.title)):
            score += 0.8

        if score > 0:
            scored.append((score, sec))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    selected = [sec for _, sec in scored[:top_k]]

    # Always return helpful default overview when general question matches lightly
    if not selected and sections:
        selected = [sec for sec in sections if norm_role in sec.roles][:2]

    actions: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for sec in selected:
        for route in sec.routes:
            if route.path in seen_paths:
                continue
            if not _is_route_allowed_for_role(route.path, norm_role):
                continue
            seen_paths.add(route.path)
            actions.append(
                {
                    "label": route.label,
                    "path": route.path,
                    "description": route.description,
                }
            )
            if len(actions) >= 4:
                break
        if len(actions) >= 4:
            break

    return {
        "faq_passages": [
            {
                "section_id": sec.section_id,
                "title": sec.title,
                "excerpt": sec.content,
            }
            for sec in selected
        ],
        "recommended_actions": actions,
    }
