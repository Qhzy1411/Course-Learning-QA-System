"""Read only visible text on PDF pages or PPTX slides. No notes, attachments or macros."""

import io
import posixpath
import re
import threading
import zipfile

import pymupdf
from defusedxml.ElementTree import fromstring

from .common import require

pdf_lock = threading.Lock()


def pdf_pages(raw):
    with pdf_lock, pymupdf.open(stream=raw, filetype="pdf") as pdf:
        require(not pdf.needs_pass and len(pdf) <= 500, "加密或页数超限", 422)
        return [(f"第 {i} 页", p.get_text(sort=True)) for i, p in enumerate(pdf, 1)]


def slides(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = {
            i.filename: i
            for i in z.infolist()
            if re.fullmatch(
                r"ppt/(slides/slide\d+\.xml|presentation.xml|_rels/presentation.xml.rels)",
                i.filename,
            )
        }
        require(
            sum(i.file_size for i in names.values()) < 60_000_000, "课件解压后过大", 422
        )

        def read(n):
            return fromstring(z.read(names[n]))

        rel = {
            e.get("Id"): e.get("Target")
            for e in read("ppt/_rels/presentation.xml.rels")
        }
        slide_ids = read("ppt/presentation.xml").findall("./{*}sldIdLst/{*}sldId")
        require(len(slide_ids) <= 500, "幻灯片超过 500 页", 422)
        result = []
        for i, tag in enumerate(slide_ids, 1):
            key = next(v for k, v in tag.attrib.items() if k.endswith("}id"))
            n = posixpath.normpath(posixpath.join("ppt", rel[key])).lstrip("/")
            root = read(n)
            if root.get("show") == "0":
                continue
            paragraphs = [
                "".join(t.text or "" for t in p.findall(".//{*}t"))
                for p in root.findall(".//{*}p")
            ]
            result.append((f"幻灯片 {i}", "\n".join(paragraphs)))
        return result


def parse(raw, ext):
    require(0 < len(raw) <= 20 * 1024**2, "文件应为 1 字节至 20 MB", 422)
    if ext == "pdf":
        pages = pdf_pages(raw)
    elif ext == "pptx":
        pages = slides(raw)
    else:
        require(ext in ("md", "txt"), "请转为 PPTX、文本型 PDF、Markdown 或 TXT", 422)
        pages = []
        heading = ""
        for i, s in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
            if ext == "md" and s.startswith("#"):
                heading = s.lstrip("# ").strip()[:60] + " · "
            pages.append((heading + f"第 {i} 段", s))
    result = [
        (loc, re.sub(r"[ \t]+", " ", s).strip())
        for loc, s in pages
        if s.strip() or ext in ("pdf", "pptx")
    ]
    require(
        result
        and any(s for _, s in result)
        and len(result) <= 5000
        and sum(len(s) for _, s in result) < 4000000,
        "无可用文字或文字过多，请先转换或分章",
        422,
    )
    return result
