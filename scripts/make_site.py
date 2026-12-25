"""
Makes docs/index.html: the whole documentation as one web page, for GitHub Pages.

    python scripts/make_site.py
    python scripts/make_site.py --repo https://github.com/<user>/<repository>

The page is built from the Markdown pages docs/01-...md to docs/14-...md, so it never says
something different from them. It is one self-contained file: no other web site is loaded,
the pictures come from docs/img. Dark theme with red and purple, flat colours, line icons.

GitHub: repository Settings > Pages > Deploy from a branch > main, folder /docs.
"""
from __future__ import annotations

import argparse
import html
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bemypen import icons  # noqa: E402

DOCS = ROOT / "docs"

# sidebar: (group title, [(file stem, icon)])
GROUPS = [
    ("Start", [("01-what-is-bemypen", "star"), ("02-install-and-uninstall", "download")]),
    ("Notes", [("03-live-notes", "live"), ("04-screen-recording", "rec"), ("05-library-and-tutor", "library")]),
    ("AI on your PC", [("06-ai-web-page", "globe"), ("13-visualizer", "image"), ("14-telegram", "send"),
                       ("07-models-and-memory", "chip")]),
    ("Reference", [("08-folders-and-git", "folder"), ("09-settings", "system"), ("10-privacy", "incognito"),
                   ("11-troubleshooting", "help"), ("12-for-developers", "bolt")]),
]
FEATURES = [
    ("live", "Live notes", "Writes down what your speakers play, with timestamps, in any meeting or video app.", "03-live-notes"),
    ("library", "Library and tutor", "Read, search and export notes. Summaries, questions, quizzes and a voice that reads to you.", "05-library-and-tutor"),
    ("chat", "Chat with your files", "A local chat for questions and code. Add PDFs or a whole folder and it answers from them.", "06-ai-web-page"),
    ("mic", "Chat room", "Talk to BeMyPen and hear the answer. Speech in, speech out, on your own PC.", "06-ai-web-page"),
    ("teacher", "Classroom", "Give Teacher your study material per subject and be taught, quizzed and corrected from it.", "06-ai-web-page"),
    ("image", "Visualizer", "Describe a picture and your graphics card draws it, or change one of your own pictures.", "13-visualizer"),
    ("send", "Telegram", "Optional: chat and make pictures from your phone, locked with an access code.", "14-telegram"),
    ("incognito", "Private by design", "Models, notes and settings stay in one folder on your PC. No account, no subscription.", "10-privacy"),
]
STEPS = [
    ("Get the folder", "Download the ZIP of the repository, or clone it with Git."),
    ("Double-click install.bat", "It sets up Python, the program and shortcuts, and offers graphics card support and an AI model."),
    ("Press Start notes", "Join your class or meeting and listen. BeMyPen writes."),
    ("Open the AI web page", "Type http://localhost:7777 into your browser for chat, voice, pictures and the Classroom."),
]


def icon(name: str, size: int = 18) -> str:
    return icons.svg(name, "currentColor", size).replace("<svg ", '<svg class="ic" aria-hidden="true" ', 1)


def picture_size(src: str) -> str:
    """width and height of a PNG in docs, as attributes: the page then keeps its layout while pictures load."""
    try:
        head = (DOCS / src).read_bytes()[:24]
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            return ' width="%d" height="%d"' % struct.unpack(">II", head[16:24])
    except OSError:
        pass
    return ""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# ----------------------------------------------------------------------------
# A small Markdown reader: exactly the forms the BeMyPen pages use
# ----------------------------------------------------------------------------
def inline(text: str, stems: set) -> str:
    """Bold, code, links and pictures inside a line. Links to other pages become links inside this page."""
    codes: list = []

    def keep(match) -> str:   # code is taken out first, so nothing inside it is touched
        codes.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = html.escape(text, quote=False)

    def link(match) -> str:
        label, target = match.group(1), match.group(2).strip()
        page = re.fullmatch(r"(?:docs/)?([\w-]+)\.md(#[\w-]+)?", target)
        if page and page.group(1) in stems:
            return f'<a href="#{page.group(1)}">{label}</a>'
        if page and page.group(1) in ("README", "CHANGELOG"):
            return label
        if target.startswith(("http://", "https://")):
            return f'<a href="{html.escape(target)}" target="_blank" rel="noopener">{label}</a>'
        return f'<a href="{html.escape(target)}">{label}</a>'

    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", lambda m: f'<img src="{html.escape(m.group(2))}" alt="{m.group(1)}"{picture_size(m.group(2))} loading="lazy">', text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w\"=/#>])(https?://[^\s<)]+[^\s<).,;])", lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener">{m.group(1)}</a>', text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def cells(line: str) -> list:
    """The cells of a table row; a | inside `code` does not split."""
    parts, cur, in_code = [], "", False
    for ch in line.strip().strip("|"):
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return parts + [cur.strip()]


def to_html(markdown: str, stem: str, stems: set) -> tuple:
    """(title, html of the page without its title, [(id, heading)] of its sections)."""
    lines = markdown.splitlines()
    out, sections, title, i = [], [], stem, 0
    para: list = []

    def flush() -> None:
        if para:
            text = " ".join(x.strip() for x in para)
            only_picture = re.fullmatch(r"!\[[^\]]*\]\([^)]+\)", text)
            out.append(f'<figure>{inline(text, stems)}</figure>' if only_picture else f"<p>{inline(text, stems)}</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(block))}</code></pre>")
        elif re.match(r"#{1,4} ", line):
            flush()
            level, text = len(line.split(" ")[0]), line.split(" ", 1)[1].strip()
            if level == 1:
                title = re.sub(r"^\d+\s+", "", text)
            else:
                anchor = f"{stem}--{slug(text)}"
                if level == 2:
                    sections.append((anchor, text))
                out.append(f'<h{level + 1} id="{anchor}">{inline(text, stems)}</h{level + 1}>')
        elif line.startswith("|") and i + 1 < len(lines) and re.match(r"\|[\s:|-]+\|?\s*$", lines[i + 1]):
            flush()
            head = cells(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(cells(lines[i]))
                i += 1
            body = "".join("<tr>" + "".join(f"<td>{inline(c, stems)}</td>" for c in row) + "</tr>" for row in rows)
            out.append('<div class="table"><table><thead><tr>' + "".join(f"<th>{inline(c, stems)}</th>" for c in head)
                       + f"</tr></thead><tbody>{body}</tbody></table></div>")
            continue
        elif re.match(r"\s*([-*]|\d+\.) ", line):
            flush()
            ordered = bool(re.match(r"\s*\d+\. ", line))
            items: list = []
            while i < len(lines) and (re.match(r"\s*([-*]|\d+\.) ", lines[i]) or (lines[i].startswith((" ", "\t")) and lines[i].strip() and items)):
                if re.match(r"\s*([-*]|\d+\.) ", lines[i]):
                    items.append(re.sub(r"^\s*([-*]|\d+\.) ", "", lines[i]))
                else:
                    items[-1] += " " + lines[i].strip()   # a wrapped line of the same point
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x, stems)}</li>" for x in items) + f"</{tag}>")
            continue
        elif not line.strip():
            flush()
        else:
            para.append(line)
        i += 1
    flush()
    return title, "\n".join(out), sections


CSS = """
:root { --bg:#0B0B0F; --panel:#121217; --field:#18181F; --line:#262631; --text:#ECECF1; --soft:#C9C9D4; --muted:#8E8EA0;
        --purple:#8B5CF6; --purple-hi:#A78BFA; --purple-bg:#211A38; --red:#E5484D; --red-hi:#F2676B; --red-bg:#33161A; }
* { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 20px; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.65 "Segoe UI", Inter, Roboto, Arial, sans-serif; }
a { color: var(--purple-hi); text-decoration: none; } a:hover { text-decoration: underline; }
.ic { flex: none; vertical-align: -3px; }
#menu { display: none; }
.side { position: fixed; top: 0; left: 0; bottom: 0; width: 280px; background: var(--panel); border-right: 1px solid var(--line);
        overflow-y: auto; padding: 0 0 30px; }
.brand { display: flex; align-items: center; gap: 12px; padding: 20px 22px 18px; border-bottom: 2px solid var(--red); color: var(--text); }
.brand:hover { text-decoration: none; }
.brand img { width: 40px; height: 40px; image-rendering: pixelated; }
.brand b { font-size: 19px; display: block; line-height: 1.2; } .brand small { color: var(--muted); }
.side h4 { margin: 20px 22px 6px; font-size: 11px; letter-spacing: 1.4px; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.side a.nav { display: flex; align-items: center; gap: 10px; padding: 8px 22px; color: var(--soft); border-left: 3px solid transparent; }
.side a.nav:hover { background: var(--field); color: var(--text); text-decoration: none; }
.side a.nav.on { border-left-color: var(--red); background: var(--field); color: var(--text); }
main { margin-left: 280px; padding: 0 44px 80px; }
.wrap { max-width: 900px; margin: 0 auto; }
.hero { padding: 64px 0 34px; border-bottom: 1px solid var(--line); }
.hero img.logo { width: 76px; height: 76px; image-rendering: pixelated; display: block; margin-bottom: 18px; }
.hero h1 { font-size: 44px; line-height: 1.1; margin: 0 0 12px; letter-spacing: -0.5px; }
.hero h1 span { color: var(--red-hi); }
.hero p.lead { font-size: 19px; color: var(--soft); max-width: 700px; margin: 0 0 24px; }
.btn { display: inline-flex; align-items: center; gap: 9px; padding: 11px 18px; border: 1px solid var(--line); background: var(--field);
       color: var(--text); font-weight: 600; margin: 0 10px 10px 0; }
.btn:hover { text-decoration: none; border-color: var(--purple); }
.btn.red { background: var(--red); border-color: var(--red); color: #fff; } .btn.red:hover { background: var(--red-hi); border-color: var(--red-hi); }
.tagline { color: var(--muted); font-size: 14px; margin-top: 8px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; margin: 30px 0 10px; }
.cardlink { display: block; background: var(--panel); border: 1px solid var(--line); padding: 18px 18px 16px; color: var(--text); }
.cardlink:hover { text-decoration: none; border-color: var(--purple); }
.cardlink .ic { color: var(--red-hi); } .cardlink b { display: block; margin: 10px 0 4px; font-size: 16.5px; }
.cardlink span { color: var(--muted); font-size: 14.5px; line-height: 1.5; display: block; }
.steps { counter-reset: step; list-style: none; padding: 0; margin: 18px 0 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 14px; }
.steps li { counter-increment: step; border-top: 2px solid var(--purple); padding: 12px 0 0; color: var(--muted); font-size: 14.5px; }
.steps li::before { content: counter(step); display: block; color: var(--purple-hi); font-weight: 700; font-size: 22px; }
.steps li b { display: block; color: var(--text); font-size: 16px; margin-bottom: 2px; }
h2.band { font-size: 13px; letter-spacing: 1.6px; text-transform: uppercase; color: var(--muted); margin: 44px 0 0; }
section.page { padding: 52px 0 8px; border-bottom: 1px solid var(--line); }
section.page > h2 { font-size: 31px; margin: 0 0 6px; display: flex; align-items: center; gap: 12px; letter-spacing: -0.3px; }
section.page > h2 .ic { color: var(--red-hi); }
section.page .jump { display: flex; flex-wrap: wrap; gap: 6px 8px; margin: 10px 0 22px; }
section.page .jump a { font-size: 13.5px; padding: 3px 10px; border: 1px solid var(--line); color: var(--soft); }
section.page .jump a:hover { border-color: var(--purple); text-decoration: none; color: var(--text); }
h3 { font-size: 21px; margin: 34px 0 10px; padding-top: 4px; } h4 { font-size: 17px; margin: 26px 0 8px; color: var(--soft); }
p, li { color: var(--soft); } p { margin: 0 0 14px; } b { color: var(--text); }
p, li, td, th, h1, h2, h3, h4, .cardlink span { overflow-wrap: break-word; }
.wrap, section.page { min-width: 0; }
ul, ol { padding-left: 24px; margin: 0 0 16px; } li { margin: 5px 0; }
code { font: 14px/1.5 Consolas, "Cascadia Mono", monospace; background: var(--field); border: 1px solid var(--line); padding: 1px 6px; color: #E7E3FA; }
pre { background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--purple); padding: 14px 16px; overflow-x: auto; margin: 0 0 18px; }
pre code { background: none; border: 0; padding: 0; color: var(--text); }
.table { overflow-x: auto; margin: 0 0 18px; border: 1px solid var(--line); }
table { border-collapse: collapse; width: 100%; font-size: 15px; }
th { text-align: left; background: var(--field); color: var(--text); font-size: 12px; letter-spacing: 1px; text-transform: uppercase; padding: 10px 14px; }
td { padding: 10px 14px; border-top: 1px solid var(--line); vertical-align: top; color: var(--soft); }
figure { margin: 6px 0 22px; } figure img, p img { max-width: 100%; height: auto; border: 1px solid var(--line); display: block; }
footer { padding: 34px 0 0; color: var(--muted); font-size: 14px; }
.top { display: none; }
@media (max-width: 900px) {
  .top { display: flex; align-items: center; gap: 12px; position: sticky; top: 0; z-index: 3; background: var(--panel);
         border-bottom: 2px solid var(--red); padding: 10px 16px; }
  .top img { width: 28px; height: 28px; image-rendering: pixelated; } .top b { flex: 1; }
  .top label { border: 1px solid var(--line); padding: 5px 12px; cursor: pointer; }
  .side { transform: translateX(-100%); z-index: 4; width: min(300px, 86vw); }
  #menu:checked ~ .side { transform: none; }
  main { margin-left: 0; padding: 0 18px 60px; }
  html { scroll-padding-top: 64px; }
  .hero { padding: 34px 0 24px; } .hero h1 { font-size: 34px; }
  p, li, td, th, h1, h2, h3, h4 { overflow-wrap: anywhere; }
}
@media print { .side, .top { display: none; } main { margin: 0; } body { background: #fff; color: #000; } p, li, td { color: #111; } }
"""

SCRIPT = """
// marks the page you are reading in the side menu, and closes the menu on phones after a tap
const links = [...document.querySelectorAll('.side a.nav')];
const pages = links.map((a) => document.getElementById(a.getAttribute('href').slice(1))).filter(Boolean);
function mark() {
  let now = pages[0];
  for (const p of pages) if (p.getBoundingClientRect().top <= 120) now = p;
  links.forEach((a) => a.classList.toggle('on', now && a.getAttribute('href') === '#' + now.id));
}
addEventListener('scroll', mark, { passive: true }); mark();
links.forEach((a) => a.addEventListener('click', () => { document.getElementById('menu').checked = false; }));
"""


def build(repo: str = "") -> Path:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    stems = {stem for _group, items in GROUPS for stem, _icon in items}
    missing = [s for s in sorted(stems) if not (DOCS / f"{s}.md").is_file()]
    if missing:
        raise SystemExit(f"missing documentation pages: {missing}")
    extra = sorted(p.stem for p in DOCS.glob("[0-9][0-9]-*.md") if p.stem not in stems)
    if extra:
        raise SystemExit(f"these pages are not in the side menu yet (add them to GROUPS): {extra}")

    nav, body = [], []
    for group, items in GROUPS:
        nav.append(f"<h4>{html.escape(group)}</h4>")
        for stem, icon_name in items:
            title, content, sections = to_html((DOCS / f"{stem}.md").read_text(encoding="utf-8"), stem, stems)
            nav.append(f'<a class="nav" href="#{stem}">{icon(icon_name)}<span>{html.escape(title)}</span></a>')
            jump = "".join(f'<a href="#{a}">{html.escape(t)}</a>' for a, t in sections)
            body.append(f'<section class="page" id="{stem}"><h2>{icon(icon_name, 26)}{html.escape(title)}</h2>'
                        + (f'<div class="jump">{jump}</div>' if len(sections) > 1 else "") + content + "</section>")

    cards = "".join(f'<a class="cardlink" href="#{target}">{icon(i, 24)}<b>{html.escape(t)}</b><span>{html.escape(d)}</span></a>'
                    for i, t, d, target in FEATURES)
    steps = "".join(f"<li><b>{html.escape(t)}</b>{html.escape(d)}</li>" for t, d in STEPS)
    repo_button = (f'<a class="btn" href="{html.escape(repo)}" target="_blank" rel="noopener">{icon("link")}View on GitHub</a>'
                   f'<a class="btn" href="{html.escape(repo.rstrip("/"))}/archive/refs/heads/main.zip">{icon("download")}Download ZIP</a>') if repo else ""
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BeMyPen - documentation</title>
<meta name="description" content="BeMyPen: a private study and meeting companion that runs on your own PC. Live notes, tutor, voice chat, pictures. Made by Beebotix.">
<link rel="icon" href="img/logo.png">
<style>{CSS}</style>
</head>
<body>
<input type="checkbox" id="menu">
<div class="top"><img src="img/logo.png" alt=""><b>BeMyPen</b><label for="menu">Menu</label></div>
<nav class="side">
  <a class="brand" href="#home"><img src="img/logo.png" alt="BeMyPen logo"><span><b>BeMyPen</b><small>Documentation - V{version}</small></span></a>
  <h4>Overview</h4>
  <a class="nav" href="#home">{icon("book")}<span>Home</span></a>
  {"".join(nav)}
</nav>
<main><div class="wrap">
<section class="hero" id="home">
  <img class="logo" src="img/logo.png" alt="BeMyPen logo">
  <h1>Your notes, tutor and AI.<br><span>On your own PC.</span></h1>
  <p class="lead">BeMyPen listens to your online class or meeting and writes the notes. Afterwards it summarises them, reads them aloud,
  teaches you from your own files, talks with you by voice and draws pictures. Free, no account, for Windows 10 and 11.</p>
  <a class="btn red" href="#02-install-and-uninstall">{icon("download")}Install</a><a class="btn" href="#01-what-is-bemypen">{icon("book")}What is BeMyPen</a>{repo_button}
  <p class="tagline">Version {version}, made by BeeBotix. Free software (GPL v3). Built for a laptop with a 4 GB NVIDIA card; runs without one, more slowly.</p>
  <div class="grid">{cards}</div>
  <h2 class="band">Start in four steps</h2>
  <ol class="steps">{steps}</ol>
</section>
{"".join(body)}
<footer>BeMyPen V{version}, made by BeeBotix. Free software under the GNU General Public License version 3. This page is made from the Markdown pages in the docs folder with scripts/make_site.py.</footer>
</div></main>
<script>{SCRIPT}</script>
</body>
</html>
"""
    target = DOCS / "index.html"
    target.write_text(page, encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")   # GitHub Pages: serve the files as they are
    return target


def check(target: Path) -> list:
    """Problems in the finished page: links that go nowhere, pictures that are missing, leftover Markdown."""
    text = target.read_text(encoding="utf-8")
    ids = set(re.findall(r'id="([^"]+)"', text))
    problems = [f"link to #{a} goes nowhere" for a in sorted(set(re.findall(r'href="#([^"]+)"', text)) - ids)]
    problems += [f"picture {src} is missing" for src in sorted(set(re.findall(r'<img[^>]+src="([^"]+)"', text)))
                 if not src.startswith("http") and not (DOCS / src).is_file()]
    visible = re.sub(r"<(pre|code|style|script)[^>]*>.*?</\1>", "", text, flags=re.S)
    problems += [f"leftover Markdown: {m}" for m in re.findall(r"\*\*[^*<]{1,40}\*\*|\]\([^)]{1,60}\)|^#{1,4} .{0,40}", visible, flags=re.M)[:10]]
    problems += [f"link to a Markdown file: {m}" for m in sorted(set(re.findall(r'href="([^"#]+\.md)[^"]*"', text)))]
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description="Make docs/index.html from the Markdown pages")
    parser.add_argument("--repo", default="", help="address of the GitHub repository, for the View on GitHub button")
    args = parser.parse_args()
    target = build(args.repo)
    problems = check(target)
    print(f"{target.relative_to(ROOT)}: {target.stat().st_size // 1024} KB")
    for problem in problems:
        print("  problem:", problem)
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
