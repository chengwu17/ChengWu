"""语料加载与切分。

切分策略(答辩要讲):
- 一级切分:按 ## 标题分节,保持章节语义完整(口腔科普 FAQ 多为短问答,不宜机械按长度切);
- 二级切分:章节超过 CHUNK_SIZE 字符时,按固定长度滑窗切分,相邻片段重叠 CHUNK_OVERLAP 字符;
- 元数据:每篇文档带"发布年份",用于回答中的政策/资料时效标注。
"""
import hashlib
import re
from pathlib import Path

import config

_META_YEAR = re.compile(r"[-*]\s*发布年份[:：]\s*(\d{4})")
_HEADING2 = re.compile(r"^##\s+(.*)$")


def _split_sections(body: str) -> list[tuple[str, str]]:
    """按 ## 标题把正文拆成 (章节名, 正文) 列表;第一个标题之前的内容归入"导语"。"""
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


def load_documents(seed_dir=None) -> list[dict]:
    """读取 seed_docs 下的 .md/.txt,返回 [{"doc": 文档名, "year": 发布年份, "sections": [(标题, 正文)]}]。"""
    seed_dir = Path(seed_dir or config.SEED_DIR)
    documents = []
    for path in sorted(seed_dir.glob("*")):
        if path.suffix.lower() not in {".md", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8")
        title = path.stem
        year = "2024"
        body_lines = []
        for line in text.splitlines():
            if line.startswith("# ") and not body_lines:
                title = line[2:].strip()
                continue
            if line.startswith("- 语料性质"):
                continue
            m = _META_YEAR.search(line)
            if m:
                year = m.group(1)
                continue
            body_lines.append(line)
        body = "\n".join(body_lines)
        sections = _split_sections(body)
        documents.append({"doc": title, "year": year, "sections": sections})
    return documents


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


def build_chunks(seed_dir=None) -> list[dict]:
    """加载语料并切分为片段,返回带元数据的 chunk 列表。"""
    documents = load_documents(seed_dir)
    chunks = []
    for doc in documents:
        for section_title, section_text in doc["sections"]:
            for piece in chunk_text(section_text):
                cid = hashlib.md5(
                    f"{doc['doc']}|{section_title}|{piece[:40]}".encode("utf-8")
                ).hexdigest()[:12]
                chunks.append({
                    "id": cid,
                    "doc": doc["doc"],
                    "year": doc["year"],
                    "section": section_title,
                    "text": piece,
                })
    return chunks


if __name__ == "__main__":
    docs = load_documents()
    for d in docs:
        print(f"《{d['doc']}》 {d['year']} 年,{len(d['sections'])} 节")
    chunks = build_chunks()
    print(f"共切出 {len(chunks)} 个片段")
