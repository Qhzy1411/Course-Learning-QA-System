"""Produce static page images separately from the search index. Never serve source files."""

import io
import logging
import os
import re
import tempfile
import threading
import zipfile
from pathlib import Path
from xml.etree.ElementTree import tostring

import pymupdf
from defusedxml.ElementTree import fromstring

from .common import db
from .extract import pdf_lock


def thumbnail(data):
    with pdf_lock:
        pix = pymupdf.Pixmap(data)
        pix.shrink(3)
        return pix.tobytes("jpeg", jpg_quality=76)


def pdf_images(raw, numbers):
    with pdf_lock:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    try:
        for number in numbers:
            with pdf_lock:
                page = doc[number - 1]
                scale = 2048 / max(page.rect.width, page.rect.height)
                pix = page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=False
                )
                image = pix.tobytes("jpeg", jpg_quality=90)
            yield number, image
    finally:
        with pdf_lock:
            doc.close()


def safe_slides(raw, path):
    """Limit desktop Office to plain OOXML presentations and embedded slide resources."""
    with (
        zipfile.ZipFile(io.BytesIO(raw)) as z,
        zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as output,
    ):
        entries = z.infolist()
        if len(entries) > 12000 or sum(f.file_size for f in entries) > 150_000_000:
            raise ValueError("PPTX size limit")
        for info in entries:
            name = info.filename
            if info.is_dir():
                continue
            if (
                name.startswith(("/", "\\"))
                or ".." in Path(name).parts
                or name.lower().endswith(".bin")
                or name.lower().startswith(("ppt/activex/", "ppt/embeddings/"))
            ):
                raise ValueError("Unsupported embedded content")
            data = z.read(info)
            if name.endswith(".rels"):
                root = fromstring(data)
                for node in list(root):
                    target = node.get("Target", "")
                    if (
                        node.get("TargetMode", "").lower() == "external"
                        or ":" in target
                        or "\\" in target
                        or target.startswith("//")
                    ):
                        root.remove(node)
                data = tostring(root, encoding="utf-8", xml_declaration=True)
            if name == "[Content_Types].xml" and b"macroenabled" in data.lower():
                raise ValueError("Macros are not supported")
            output.writestr(name, data)


def pptx_images(raw, numbers):
    if os.name != "nt" or os.getenv("ATLAS_NO_OFFICE"):
        raise RuntimeError("PowerPoint renderer unavailable")
    import pythoncom
    import win32com.client

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "slides.pptx"
        out = Path(tmp) / "page.jpg"
        safe_slides(raw, path)
        pythoncom.CoInitialize()
        try:
            app = win32com.client.Dispatch("PowerPoint.Application")
            old = app.AutomationSecurity
            try:
                app.AutomationSecurity = 3
                pres = app.Presentations.Open(str(path), True, False, False)
            finally:
                app.AutomationSecurity = old
            try:
                w, h = pres.PageSetup.SlideWidth, pres.PageSetup.SlideHeight
                factor = 1920 / max(w, h)
                for n in numbers:
                    slide = pres.Slides(n)
                    if slide.SlideShowTransition.Hidden:
                        continue
                    slide.Export(str(out), "JPG", round(w * factor), round(h * factor))
                    yield n, out.read_bytes()
                    out.unlink()
            finally:
                pres.Close()
        finally:
            pythoncom.CoUninitialize()


def render_next():
    with db("catalog") as c:
        job = c.execute("""SELECT doc,ext,file FROM rendering JOIN docs ON docs.id=doc
            WHERE state IN ('ready','live','stopped') ORDER BY rendering.rowid LIMIT 1""").fetchone()
        if not job:
            return False
        key, ext, raw = job
        pages = {
            int(re.search(r"\d+", loc)[0]): pid
            for pid, loc in c.execute(
                "SELECT id,loc FROM pages WHERE doc=? ORDER BY id", (key,)
            )
        }
    try:
        render = pdf_images if ext == "pdf" else pptx_images
        for number, data in render(raw, pages):
            with db("catalog", True) as c:
                if not c.execute(
                    "SELECT 1 FROM rendering WHERE doc=?", (key,)
                ).fetchone():
                    break
                c.execute(
                    "INSERT OR REPLACE INTO visuals SELECT id,?,? FROM pages WHERE id=? AND doc=?",
                    (ext, data, pages[number], key),
                )
    except Exception as e:
        logging.warning("Preview unavailable doc=%s error=%s", key, type(e).__name__)
    finally:
        with db("catalog", True) as c:
            c.execute("DELETE FROM rendering WHERE doc=?", (key,))
    return True


def start():
    def worker():
        while True:
            try:
                if render_next():
                    continue
            except Exception as e:
                logging.error("Preview queue %s", type(e).__name__)
            threading.Event().wait(1)

    threading.Thread(target=worker, daemon=True).start()
