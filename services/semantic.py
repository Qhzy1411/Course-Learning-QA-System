"""Course-local BGE index. Only approved page ids participate in retrieval."""

import logging
import os
import threading
from pathlib import Path
from .common import ROOT, db, schema

encoder = None
log = logging.getLogger(__name__)


class Encoder:
    def __init__(self, folder):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.inputs = {i.name for i in self.session.get_inputs()}

    def encode(self, texts):
        import numpy as np

        enc = self.tokenizer.encode_batch(texts)
        data = {
            k: np.array([getattr(x, attr) for x in enc], dtype=np.int64)
            for k, attr in [
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            ]
            if k in self.inputs
        }
        out = self.session.run(None, data)[0][:, 0, :].copy()
        return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def setup():
    schema(
        "catalog",
        """CREATE TABLE IF NOT EXISTS bge_v1(
        page INTEGER REFERENCES pages(id) ON DELETE CASCADE,
        offset INTEGER,vector BLOB NOT NULL,PRIMARY KEY(page,offset));""",
    )


def batch():
    with db("catalog") as c:
        pages = c.execute("""SELECT p.id,p.doc,p.body FROM pages p JOIN docs d ON p.doc=d.id
        WHERE d.state='live' AND length(p.body)>=8 AND d.kind IN ('课件','电子教材','笔记')
        AND NOT EXISTS(SELECT 1 FROM bge_v1 b WHERE b.page=p.id)
        ORDER BY p.id DESC LIMIT 6""").fetchall()
    if not pages:
        return False
    chunks = [
        (p["id"], p["doc"], i, p["body"][i : i + 220])
        for p in pages
        for i in range(0, min(12000, max(1, len(p["body"]) - 44)), 176)
    ]
    values = []
    for i in range(0, len(chunks), 8):
        part = chunks[i : i + 8]
        vectors = encoder.encode([x[3] for x in part])
        values.extend(
            (offset, v.astype("<f4").tobytes(), pid, doc, body)
            for (pid, doc, offset, body), v in zip(part, vectors, strict=True)
        )
    with db("catalog", True) as c:
        c.executemany(
            """INSERT OR IGNORE INTO bge_v1(page,offset,vector)
           SELECT p.id,?,? FROM pages p JOIN docs d ON p.doc=d.id WHERE p.id=? AND p.doc=?
           AND d.state='live' AND substr(p.body,?+1,220)=?""",
            [
                (offset, v, pid, doc, offset, body)
                for offset, v, pid, doc, body in values
            ],
        )
    return True


def start():
    global encoder
    folder = Path(os.getenv("ATLAS_BGE", ROOT / "local/bge"))
    if (
        os.getenv("ATLAS_NO_MODEL")
        or os.getenv("ATLAS_NO_BGE")
        or not (folder / "model.onnx").is_file()
    ):
        return
    setup()

    def work():
        global encoder
        try:
            encoder = Encoder(folder)
            while True:
                threading.Event().wait(0.04 if batch() else 4)
        except Exception as exc:
            encoder = None
            log.warning("BGE unavailable: %s", type(exc).__name__)

    threading.Thread(target=work, daemon=True).start()


def fuse(c, scope, query, lexical, limit):
    if encoder is None or not scope or len(query.strip()) < 2:
        return lexical
    try:
        import numpy as np

        ids = ",".join("?" for _ in scope)
        records = c.execute(
            f"""SELECT b.page,b.offset,b.vector FROM bge_v1 b
         JOIN pages p ON p.id=b.page WHERE p.doc IN ({ids})""",
            tuple(scope),
        ).fetchall()
        if not records:
            return lexical
        query_vec = encoder.encode(
            ["为这个句子生成表示以用于检索相关文章：" + query[:230]]
        )[0]
        matrix = np.frombuffer(
            b"".join(r["vector"] for r in records), dtype="<f4"
        ).reshape(len(records), -1)
        scores = np.einsum("ij,j->i", matrix, query_vec)
        picks = {r["page"]: dict(r, match="关键词") for r in lexical}
        ranks = {r["page"]: 1.1 / (12 + rank) for rank, r in enumerate(lexical, 1)}
        seen = set()
        for index in np.argsort(-scores):
            if scores[index] < 0.56 or len(seen) >= 10:
                break
            row = records[index]
            pid = row["page"]
            if pid in seen:
                continue
            seen.add(pid)
            ranks[pid] = ranks.get(pid, 0) + (
                1.2 if scores[index] >= 0.64 else 1.04
            ) / (12 + len(seen))
            if pid in picks:
                picks[pid]["match"] = "关键词与语义"
                if row["offset"] > 300 and scores[index] >= 0.65:
                    text = c.execute(
                        "SELECT body FROM pages WHERE id=?", (pid,)
                    ).fetchone()[0]
                    pos = max(0, row["offset"] - 65)
                    picks[pid]["text"] = text[pos : pos + 420]
                continue
            page = c.execute(
                "SELECT doc,loc,body FROM pages WHERE id=?", (pid,)
            ).fetchone()
            pos = max(0, row["offset"] - 65)
            picks[pid] = {
                **scope[page["doc"]],
                "page": pid,
                "loc": page["loc"],
                "text": page["body"][pos : pos + 420],
                "match": "语义",
            }
        if lexical:
            ranks[lexical[0]["page"]] += 0.12
        ordered = sorted(picks, key=lambda p: -ranks[p])
        result = []
        for pid in ordered:
            r = picks[pid]
            if any(x["text"] == r["text"] for x in result):
                continue
            result.append(r)
            if len(result) == limit:
                break
        return result
    except Exception as e:
        log.warning("Keyword fallback: %s", type(e).__name__)
        return lexical
