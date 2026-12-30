"""语料加载与切分:支持 md/txt/docx/pdf 四种格式 + FAQ JSON。

切分策略(答辩要讲):
- 一级切分:按 ## 标题分节,保持章节语义完整(口腔科普 FAQ 多为短问答,不宜机械按长度切);
- 二级切分:章节超过 CHUNK_SIZE 字符时按固定长度滑窗切分,相邻片段重叠 CHUNK_OVERLAP;
- FAQ:每条问答作为独立片段入库,便于精确检索;
- 元数据:每篇文档带发布年份与发布机构,用于引用溯源与政策时效标注。
"""
import hashlib
import json
import re
from pathlib import Path

import config

_META_YEAR = re.compile(r"[-*]\s*发布年份[:：]\s*(\d{4})")
_META_ORG = re.compile(r"[-*]\s*发布机构[:：]\s*(.+)$")
_META_SKIP = re.compile(r"^[-*]\s*(发布年份|发布机构|语料性质|来源)[:：]")
_HEADING2 = re.compile(r"^##\s+(.*)$")

DOC_SUFFIXES = {".md", ".txt", ".docx", ".pdf"}


def _read_text(path: Path) -> str:
    """按扩展名读取文本:md/txt 直读,docx 用 python-docx,pdf 用 pypdf。"""
    suffix = path.suffix.lower()
    if suffix in {".md", ".txt"}:
        return path.read_text(encoding="utf-8")
    if suffix == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError("解析 docx 需要 python-docx,请先执行 pip install python-docx") from exc
        return "\n".join(p.text for p in Document(str(path)).paragraphs)
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("解析 pdf 需要 pypdf,请先执行 pip install pypdf") from exc
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    raise ValueError(f"不支持的格式: {suffix}")


def _split_sections(body: str) -> list[tuple[str, str]]:
    """按 ## 标题把正文拆成 (章节名, 正文) 列表;第一个标题之前的内容归入'导语'。"""
    sections = []
    current_title = "导语"
    current_lines = []
    for line in body.splitlines():
        m = _HEADING2.match(line)
        if m:
            if current_lines:
                sections.append((current_title, "\n".join(current_lines)))
            current_title = m.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_title, "\n".join(current_lines)))
    return sections


def load_documents(corpus_dir=None) -> list[dict]:
    """读取 corpus 目录下全部 md/txt/docx/pdf,返回 [{"doc", "year", "org", "sections"}]。"""
    corpus_dir = Path(corpus_dir or config.CORPUS_DIR)
    documents = []
    for path in sorted(corpus_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in DOC_SUFFIXES:
            continue
        text = _read_text(path)
        title = path.stem
        year = "2024"
        org = "自建演示语料"
        body_lines = []
        for line in text.splitlines():
            stripped = line.strip()
            if line.startswith("# ") and not body_lines:
                title = re.sub(r"\s+", "", line[2:].strip())
                continue
            if _META_SKIP.match(stripped):
                m_year = _META_YEAR.search(stripped)
                m_org = _META_ORG.search(stripped)
                if m_year:
                    year = m_year.group(1)
                if m_org:
                    org = m_org.group(1)
                continue
            body_lines.append(line)
        body = "\n".join(body_lines)
        sections = _split_sections(body)
        documents.append({"doc": title, "year": year, "org": org, "sections": sections})
    return documents


def load_faqs(path=None) -> list[dict]:
    """读取 FAQ JSON(每条约 100 字,整条入库)。"""
    path = Path(path or config.FAQ_PATH)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def chunk_text(text: str, size: int = None, overlap: int = None) -> list[str]:
    """固定长度 + 重叠的滑窗切分,并压缩多余空白。"""
    size = size or config.CHUNK_SIZE
    overlap = overlap or config.CHUNK_OVERLAP
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    pieces = []
    start = 0
    while start < len(text):
        pieces.append(text[start:start + size])
        if start + size >= len(text):
            break
        start += size - overlap
    return pieces


def build_chunks(corpus_dir=None) -> list[dict]:
    """加载全部语料(文档 + FAQ)并切分为带元数据的 chunk 列表。"""
    chunks = []
    for doc in load_documents(corpus_dir):
        for section_title, section_text in doc["sections"]:
            for piece in chunk_text(section_text):
                cid = hashlib.md5(
                    f"{doc['doc']}|{section_title}|{piece[:40]}".encode("utf-8")
                ).hexdigest()[:12]
                chunks.append({
                    "id": cid,
                    "doc": doc["doc"],
                    "year": doc["year"],
                    "org": doc["org"],
                    "section": section_title,
                    "text": piece,
                })
    for faq in load_faqs():
        text = f"问:{faq['question']}\n答:{faq['answer']}"
        cid = hashlib.md5(f"faq|{faq['id']}".encode("utf-8")).hexdigest()[:12]
        chunks.append({
            "id": cid,
            "doc": "口腔健康FAQ库",
            "year": faq.get("year", "2024"),
            "org": faq.get("source", "自建演示FAQ"),
            "section": faq.get("category", "FAQ"),
            "text": text,
        })
    return chunks


if __name__ == "__main__":
    docs = load_documents()
    print(f"文档数: {len(docs)}")
    for d in docs:
        print(f"  《{d['doc']}》 {d['year']} 年 · {d['org']} · {len(d['sections'])} 节")
    faqs = load_faqs()
    chunks = build_chunks()
    print(f"FAQ 数: {len(faqs)}")
    print(f"总片段数: {len(chunks)}")
