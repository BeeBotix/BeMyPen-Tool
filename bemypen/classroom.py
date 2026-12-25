"""
Classroom: give "Teacher" your own study material and learn from it.

A class is a folder in classroom/ with the files you added (material/), a searchable
index of their text (index.json) and the conversation with Teacher (chat.json).
Teacher does not memorise the files inside the AI model. For every question it looks up
the passages that match and reads them together with the question, so its answers come
from your material and name the file they came from. Everything stays on this PC.
"""
from __future__ import annotations

import datetime as dt
import html.parser
import json
import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from . import core, llm
from .core import log

TEXT_TYPES = {".txt", ".md", ".markdown", ".rst", ".tex", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".log",
              ".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".hpp", ".cs", ".go", ".rs", ".php", ".rb", ".sql",
              ".sh", ".bat", ".ps1", ".ini", ".cfg", ".toml", ".srt", ".vtt"}
DOC_TYPES = {".pdf", ".docx", ".pptx", ".html", ".htm"}
MAX_FILE_BYTES = 80 * 1024 * 1024

TEACHER = (
    "You are Teacher, a patient personal tutor inside the BeMyPen app. The user gave you study material; the "
    "passages that match the current question are below under MATERIAL, each with its source file.\n"
    "How to teach:\n"
    "1. Teach from the material first. After each fact taken from it, name the source like [file name].\n"
    "2. Explain step by step in simple words, with one small example or analogy per idea.\n"
    "3. If the material does not cover the question, say so plainly. You may then explain from general "
    "knowledge, but start that part with 'Beyond your material:'.\n"
    "4. Finish a teaching answer with one short question that checks the user understood, unless the user "
    "asked for a quiz, a summary or a list.\n"
    "5. Answer in the language the user writes in. Use Markdown: short paragraphs, bullet points, fenced code "
    "blocks for code. No emoji.\n"
)

QUICK = {
    "Teach me": "Teach me this material from the beginning. Start with a short map of the topics it covers, then "
                "teach the first topic step by step. Stop after the first topic and ask if I am ready for the next.",
    "Quiz me": "Ask me 5 questions that test whether I understood this material, from easy to hard. Number them. "
               "Put the answers at the very end under the heading 'Answers', each with its source file.",
    "Summarise": "Summarise this material: the main ideas as bullet points, then the 5 most important things to "
                 "remember.",
    "Flashcards": "Make 10 flashcards from this material in the form 'Q: ...' and 'A: ...', one pair per card.",
    "Explain simply": "Explain the most important idea in this material as if I had never heard of the subject. "
                      "Use everyday words and one example.",
}


# ----------------------------------------------------------------------------
# Reading files
# ----------------------------------------------------------------------------
class _Strip(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def _xml_text(data: bytes, paragraph: str) -> str:
    """Text of an Office XML part: one line per paragraph element."""
    lines = []
    for node in ElementTree.fromstring(data).iter():
        if node.tag.endswith("}" + paragraph):
            text = "".join(t.text or "" for t in node.iter() if t.tag.endswith("}t"))
            if text.strip():
                lines.append(text.strip())
    return "\n".join(lines)


def extract_text(path: Path) -> str:
    """The readable text of a file. Raises ValueError with a clear reason when it cannot be read."""
    kind = path.suffix.lower()
    if kind == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("PDF files need the pypdf package. Run install.bat again.") from exc
        pages = []
        for n, page in enumerate(PdfReader(str(path)).pages, 1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[page {n}]\n{text}")
        if not pages:
            raise ValueError("this PDF has no readable text (it is probably scanned pictures)")
        return "\n\n".join(pages)
    if kind == ".docx":
        with zipfile.ZipFile(path) as z:
            return _xml_text(z.read("word/document.xml"), "p")
    if kind == ".pptx":
        with zipfile.ZipFile(path) as z:
            names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()))
            slides = [f"[slide {i}]\n{_xml_text(z.read(n), 'p')}" for i, n in enumerate(names, 1)]
        return "\n\n".join(slides)
    data = path.read_bytes()
    if kind in (".html", ".htm"):
        parser = _Strip()
        parser.feed(data.decode("utf-8", "replace"))
        return re.sub(r"\n\s*\n+", "\n\n", "".join(parser.out)).strip()
    if kind in TEXT_TYPES or b"\x00" not in data[:4096]:
        return data.decode("utf-8", "replace")
    raise ValueError(f"files of type {kind or '(none)'} cannot be read. Use text, Markdown, PDF, Word (.docx), "
                     "PowerPoint (.pptx) or web pages")


def make_chunks(text: str, size: int = 900) -> list:
    """Split text into passages of about `size` characters, cutting at paragraph or sentence ends."""
    parts, current = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = re.sub(r"[ \t]+", " ", para).strip()
        if not para:
            continue
        while len(para) > size * 1.5:  # one very long paragraph: cut at a sentence end
            cut = max(para.rfind(". ", 0, size), para.rfind("\n", 0, size), para.rfind("। ", 0, size))
            cut = cut + 1 if cut > size // 3 else size
            if current:
                parts.append(current)
                current = ""
            parts.append(para[:cut].strip())
            para = para[cut:].strip()
        if current and len(current) + len(para) + 2 > size:
            parts.append(current)
            current = ""
        current = f"{current}\n\n{para}" if current else para
    if current:
        parts.append(current)
    return parts


# ----------------------------------------------------------------------------
# Classes on disk
# ----------------------------------------------------------------------------
def _dir(class_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}", class_id or ""):
        raise ValueError("unknown class")
    return core.CLASS_DIR / class_id


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def create(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()[:80] or "New class"
    base = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()[:40] or "class"
    class_id, n = base, 2
    while (core.CLASS_DIR / class_id).exists():
        class_id, n = f"{base}-{n}", n + 1
    folder = core.CLASS_DIR / class_id
    (folder / "material").mkdir(parents=True)
    _save(folder / "class.json", dict(name=name, created=dt.datetime.now().isoformat(timespec="seconds")))
    _save(folder / "index.json", dict(chunks=[], files={}))
    return class_id


def delete(class_id: str) -> None:
    shutil.rmtree(_dir(class_id), ignore_errors=True)


def info(class_id: str) -> dict:
    folder = _dir(class_id)
    if not folder.is_dir():
        raise ValueError("unknown class")
    meta = _load(folder / "class.json", {})
    index = _load(folder / "index.json", dict(chunks=[], files={}))
    files = [dict(name=name, **details) for name, details in sorted(index.get("files", {}).items())]
    return dict(id=class_id, name=meta.get("name", class_id), created=meta.get("created", ""), files=files,
                passages=len(index.get("chunks", [])), chat=_load(folder / "chat.json", []))


def list_classes() -> list:
    out = []
    for folder in sorted(core.CLASS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if folder.is_dir() and (folder / "class.json").exists():
            data = info(folder.name)
            out.append(dict(id=data["id"], name=data["name"], files=len(data["files"]), passages=data["passages"]))
    return out


def add_file(class_id: str, filename: str, data: bytes) -> dict:
    """Save a file into the class and index its text. Returns {'name', 'chars', 'passages'}."""
    folder = _dir(class_id)
    if not folder.is_dir():
        raise ValueError("unknown class")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", Path(filename).name).strip() or "file.txt"
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("this file is larger than 80 MB")
    target = folder / "material" / name
    target.write_bytes(data)
    try:
        text = extract_text(target)
        if not text.strip():
            raise ValueError("no text was found in this file")
    except ValueError:
        target.unlink(missing_ok=True)
        raise
    except Exception as exc:
        target.unlink(missing_ok=True)
        log.exception("could not read %s", name)
        raise ValueError(f"this file could not be read ({exc})") from exc
    index = _load(folder / "index.json", dict(chunks=[], files={}))
    index["chunks"] = [c for c in index["chunks"] if c["file"] != name]
    passages = make_chunks(text)
    index["chunks"] += [dict(file=name, n=i + 1, text=p) for i, p in enumerate(passages)]
    index.setdefault("files", {})[name] = dict(chars=len(text), passages=len(passages))
    _save(folder / "index.json", index)
    return dict(name=name, chars=len(text), passages=len(passages))


def remove_file(class_id: str, name: str) -> None:
    folder = _dir(class_id)
    index = _load(folder / "index.json", dict(chunks=[], files={}))
    index["chunks"] = [c for c in index["chunks"] if c["file"] != name]
    index.get("files", {}).pop(name, None)
    _save(folder / "index.json", index)
    (folder / "material" / Path(name).name).unlink(missing_ok=True)


def clear_chat(class_id: str) -> None:
    _save(_dir(class_id) / "chat.json", [])


def save_turn(class_id: str, question: str, answer: str) -> None:
    path = _dir(class_id) / "chat.json"
    chat = _load(path, [])
    chat.append(dict(q=question, a=answer))
    _save(path, chat)


# ----------------------------------------------------------------------------
# Asking Teacher
# ----------------------------------------------------------------------------
def material_for(class_id: str, question: str, budget_tokens: int) -> tuple:
    """(text of the matching passages with their sources, list of source files used)."""
    index = _load(_dir(class_id) / "index.json", dict(chunks=[], files={}))
    chunks = index.get("chunks", [])
    picked = llm.pick_relevant(question, [c["text"] for c in chunks], budget_tokens)
    blocks, sources = [], []
    for i in picked:
        c = chunks[i]
        blocks.append(f"[source: {c['file']}, part {c['n']}]\n{c['text']}")
        if c["file"] not in sources:
            sources.append(c["file"])
    return "\n\n".join(blocks), sources


def ask(cfg: dict, class_id: str, question: str, shown: str | None = None, on_token=None,
        cancelled=lambda: False, say=lambda text: None) -> tuple:
    """Teacher answers one question from the class material. Returns (answer, source files)."""
    data = info(class_id)
    if not data["passages"]:
        raise ValueError("This class has no material yet. Add a file first, then ask Teacher.")
    ai = cfg.get("ai") or {}
    answer_tokens = int(ai.get("answer_tokens") or 900)
    recent = [(t["q"], t["a"]) for t in data["chat"][-3:]]
    fixed = llm.est_tokens(TEACHER) + llm.est_tokens(question) + sum(llm.est_tokens(q) + llm.est_tokens(a) for q, a in recent)
    budget = max(500, int(ai.get("context") or 8192) - answer_tokens - fixed - 250)
    last_error: Exception | None = None
    for _attempt in range(3):
        material, sources = material_for(class_id, question, budget)
        system = (TEACHER + f"\nCLASS: {data['name']}\nFILES: {', '.join(f['name'] for f in data['files'])}\n\n"
                  "MATERIAL\n--------\n" + material)
        messages = [{"role": "system", "content": system}]
        for q, a in recent:
            messages += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
        messages.append({"role": "user", "content": question})
        try:
            answer = llm.chat(cfg, messages, on_token, cancelled, say, temperature=0.4, max_tokens=answer_tokens)
            if answer and not cancelled():
                save_turn(class_id, shown or question, answer)
            return answer, sources
        except llm.TooLong as exc:
            last_error = exc
            budget = int(budget * 0.55)
            recent = recent[-1:]
    raise RuntimeError("The material did not fit the AI model's memory. Set a bigger \"context\" under \"ai\" "
                       "in the settings file.") from last_error
