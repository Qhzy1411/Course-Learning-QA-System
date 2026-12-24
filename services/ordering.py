"""One reading order for course lists, guides and version management."""

import re
import unicodedata

CHAPTER = re.compile(
    r"第\s*(\d+|[零〇一二三四五六七八九十百两]+)\s*[章节课讲周]|(?:chapter|chap|ch)\.?\s*(\d+)|^(\d+)(?=[. 、_\-]|$)",
    re.I,
)


def chapter_no(text):
    match = CHAPTER.search(unicodedata.normalize("NFKC", text))
    if not match:
        return None
    value = next(v for v in match.groups() if v)
    if value.isdecimal():
        return int(value)
    result = unit = 0
    for ch in value.replace("〇", "零").replace("两", "二"):
        if ch in "十百":
            result += (unit or 1) * (10 if ch == "十" else 100)
            unit = 0
        else:
            unit = "零一二三四五六七八九".index(ch)
    return result + unit


def natural(text):
    return tuple(
        int(s) if i % 2 else s.casefold()
        for i, s in enumerate(re.split(r"(\d+)", unicodedata.normalize("NFKC", text)))
    )


def arrange(docs, kinds):
    def key(d):
        title = d["title"]
        if d["kind"] == "笔记":
            return (
                d["course"],
                kinds.index(d["kind"]),
                -d["created"],
                natural(title),
                d["id"],
            )
        chapter = d.get("chapter")
        if chapter is None:
            chapter = chapter_no(title)
        return (
            d["course"],
            kinds.index(d["kind"]),
            chapter is None,
            chapter or 0,
            d.get("part") or 0,
            natural(title),
            -d["ver"],
            d["id"],
        )

    return sorted(docs, key=key)


def page_order(pages, ext):
    # Backfilled image-only pages have later database ids than their neighbors.
    if ext in ("ppt", "pptx", "pdf"):
        pages.sort(key=lambda p: natural(p["loc"]))
    return pages
