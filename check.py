"""Check that every internal link, file and fragment in dist/ resolves."""

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit


class Links(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids, self.urls = set(), []
        self.feed(path.read_text())

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                self.ids.add(value)
            if key in ("href", "src", "srcset"):
                self.urls.append(value)


root = Path("dist")
pages = {
    "/" + str(path.relative_to(root)): Links(path) for path in root.rglob("*.html")
}
errors = []
for current, page in pages.items():
    for url in page.urls:
        target = urlsplit(urljoin(current, url))
        if target.scheme or target.netloc:
            continue
        path = target.path + ("index.html" if target.path.endswith("/") else "")
        if not (root / path.lstrip("/")).is_file() or (
            target.fragment
            and (path not in pages or target.fragment not in pages[path].ids)
        ):
            errors.append(f"{current} → {url}")
print(
    f"{len(pages)} pages, {sum(len(p.urls) for p in pages.values())} references, {len(errors)} broken"
)
if errors:
    raise SystemExit("\n".join(errors))
