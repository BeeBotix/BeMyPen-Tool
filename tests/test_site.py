"""The documentation web site (docs/index.html) is complete, consistent and up to date."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("make_site", ROOT / "scripts" / "make_site.py")
make_site = importlib.util.module_from_spec(spec); spec.loader.exec_module(make_site)

index = ROOT / "docs" / "index.html"
before = index.read_text(encoding="utf-8") if index.is_file() else ""
target = make_site.build()
page = target.read_text(encoding="utf-8")
assert page == before, "docs/index.html is out of date: run  python scripts/make_site.py  and commit the result"
assert make_site.check(target) == [], make_site.check(target)

# every documentation page is on the site, with the current version, and nothing is loaded from elsewhere
pages = sorted(p.stem for p in (ROOT / "docs").glob("[0-9][0-9]-*.md"))
assert len(pages) >= 14 and all(f'<section class="page" id="{stem}">' in page for stem in pages), pages
version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
assert f"Documentation - V{version}" in page and (ROOT / "docs" / ".nojekyll").is_file()
outside = [u for u in re.findall(r'(?:src|href)="(https?://[^"]+)"', page) if "<link" in page[page.find(u) - 200:page.find(u)] or u.endswith((".js", ".css"))]
assert not outside and "<script src" not in page and "@import" not in page, outside
assert "emoji" not in page.lower() and "gradient" not in page.lower(), "house rules: no gradients, icons instead of emoji"

# the small Markdown reader: the forms the pages use
title, body, sections = make_site.to_html("""# 07 Models and memory

Text with **bold**, `code | with a bar` and a [link](13-visualizer.md) and [site](https://example.com/x).

## First part

1. one
   still one
2. two

- a
- b

| A | B |
|---|---|
| `x | y` | **z** |

![Shot](img/logo.png)

```
git status --short
<not a tag>
```
""", "07-models-and-memory", {"13-visualizer", "07-models-and-memory"})
assert title == "Models and memory" and sections == [("07-models-and-memory--first-part", "First part")]
for piece in ("<b>bold</b>", "<code>code | with a bar</code>", '<a href="#13-visualizer">link</a>', 'target="_blank" rel="noopener">site</a>',
              "<ol><li>one still one</li><li>two</li></ol>", "<ul><li>a</li><li>b</li></ul>", "<td><code>x | y</code></td><td><b>z</b></td>",
              '<figure><img src="img/logo.png" alt="Shot" width=', "git status --short\n&lt;not a tag&gt;"):
    assert piece in body, (piece, body)
print("SITE TESTS PASSED")
