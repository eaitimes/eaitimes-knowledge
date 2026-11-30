"""Query terms and excerpts for the reader-facing WeChat search."""

import re
import unicodedata
from itertools import islice

_CJK = r"[\u3400-\u9fff]"
_TOKENS = re.compile(f"{_CJK}+|[a-z0-9][a-z0-9-]*")
_QUESTION_WORDS = re.compile(
    "请问|请|帮我|给我|推荐|查找|查询|搜索|找几篇|找一下|找|有哪些|有没有|几篇|"
    "关于|相关|历史文章|历史|公众号|文章|最新|进展如何|是什么|什么|怎么样|如何|"
    "能不能|可以|吗|一下|以及|和|的"
)
_ENGLISH_STOP = frozenset(
    "a an about and are articles can could did do find for has how i is me of on or "
    "please some tell the to was were what when where which who with would you".split()
)
_SENTENCES = re.compile(r"(?<=[。！？!?])(?=[^。！？!?\s])|(?<=[。！？!?.])\s+")


def question_terms(question: str) -> dict[str, int]:
    cleaned = _QUESTION_WORDS.sub(" ", unicodedata.normalize("NFKC", question).lower())
    phrases = _TOKENS.findall(cleaned)
    weights: dict[str, int] = {}
    for term in phrases:
        if len(term) < 2 or term in _ENGLISH_STOP:
            continue
        if len(term) <= 24:
            weights[term] = 8 if len(term) > 2 else 4
    for phrase in phrases:
        if len(phrase) <= 3 or not re.fullmatch(f"{_CJK}+", phrase):
            continue
        for position in range(len(phrase) - 2):
            weights.setdefault(phrase[position:position + 3], 1)
    # Bound the number of parameterized LIKE checks per request.
    return dict(list(weights.items())[:18])


def short_excerpt(summary: str) -> str:
    text = " ".join(summary.split())
    boundary = next(islice(_SENTENCES.finditer(text), 2, 3), None)
    excerpt = text[:boundary.start()] if boundary else text
    return excerpt if len(excerpt) <= 600 else excerpt[:599].rstrip() + "…"
