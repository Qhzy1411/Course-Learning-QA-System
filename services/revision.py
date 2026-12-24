"""Build a personal revision outline from learning signals and explicit teaching decisions."""

import re
from . import semantic
from .review import question_key


def vectors(texts):
    if not texts or semantic.encoder is None:
        return None
    try:
        import numpy as np

        return np.vstack(
            [semantic.encoder.encode(texts[i : i + 8]) for i in range(0, len(texts), 8)]
        )
    except (ValueError, RuntimeError, ImportError):
        return None


def note_card(d, pages):
    # Extract sentences, retaining the original order and punctuation.
    parts = []
    for p in pages:
        for line in re.split(r"(?<=[。！？])|\n+", p["text"]):
            text = line.strip(" \t#•·")
            if text and text != d["title"] and text not in [x[1] for x in parts]:
                parts.append((p, text[:400]))
            if len(parts) >= 48:
                break
        if len(parts) >= 48:
            break
    if not parts:
        return None
    vec = vectors([d["title"]] + [t for _, t in parts])
    if vec is not None:
        rank = vec[1:] @ (vec[0] + vec[1:].mean(axis=0))
        parts = [parts[i] for i in sorted(rank.argsort()[::-1][:3])]
    else:
        parts = parts[:3]
    p = parts[0][0]
    return dict(
        id=p["id"],
        loc=p["loc"],
        prompt=f"《{d['title']}》记录了哪些要点？",
        summary="\n".join(x[1] for x in parts),
        sources=["我的笔记"],
        ai=vec is not None,
    )


def connected(a, b):
    # Guard against spurious semantic neighbours sharing only broad course vocabulary.
    tokens = set(re.findall(r"[a-zA-Z][a-zA-Z0-9]{2,}", a.lower()))
    if tokens.intersection(re.findall(r"[a-zA-Z][a-zA-Z0-9]{2,}", b.lower())):
        return True
    return any(
        a[i : i + 3] in b
        and re.fullmatch(r"[一-龥]{3}", a[i : i + 3])
        and a[i : i + 3]
        not in {
            "如何理",
            "何理解",
            "什么是",
            "是什么",
            "为什么",
            "有什么",
            "情况下",
            "有哪些",
            "的区别",
            "可以用",
            "怎样的",
        }
        for i in range(len(a) - 2)
    )


def select_cards(docs, signals):
    candidates = []
    queries = list(signals)
    selected = {}
    for d, pages in docs:
        d["outline"] = []
        if d["kind"] == "笔记":
            note = note_card(d, pages)
            if note:
                d["outline"].append(note)
                queries.append(
                    dict(text=d["title"] + " " + note["summary"], kind="我的笔记")
                )
            continue
        for p in pages:
            if p["focus"]:
                selected[p["id"]] = dict(
                    id=p["id"],
                    loc=p["loc"],
                    prompt=p["focus"],
                    summary=p["explanation"],
                    sources=["模拟教师划重点" if p["sample"] else "教师划重点"],
                    ai=False,
                )
            if p["prompt"] and not d["owner"] and d["kind"] in ("课件", "电子教材"):
                candidates.append(p)
    # Teaching decisions always survive. Only independent personal evidence can add a card.
    if queries and candidates:
        texts = [p["prompt"] + " " + p["summary"][:150] for p in candidates]
        vec = vectors(texts + [q["text"][:230] for q in queries])
        if vec is not None:
            size = len(candidates)
            for q, scores in zip(queries, vec[size:] @ vec[:size].T, strict=True):
                i = int(scores.argmax())
                p = candidates[i]
                if scores[i] < 0.62 or not connected(q["text"][:230], texts[i]):
                    continue
                if q["kind"] == "我的问答" and question_key(
                    p["prompt"]
                ) == question_key(q["text"]):
                    continue
                item = selected.setdefault(
                    p["id"],
                    dict(
                        id=p["id"],
                        loc=p["loc"],
                        prompt=p["prompt"],
                        summary=p["summary"],
                        sources=[],
                        ai=True,
                    ),
                )
                if q["kind"] not in item["sources"]:
                    item["sources"].append(q["kind"])
    for d, pages in docs:
        d["outline"].extend(selected[p["id"]] for p in pages if p["id"] in selected)
    return [d for d, _ in docs]
