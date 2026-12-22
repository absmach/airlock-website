"""Build the static site into dist/. Add --preview for a copy that opens from disk."""

import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from html import escape, unescape
from pathlib import Path

import sections
import visuals

sys.path.insert(0, ".pydeps")
try:
    import markdown
except ImportError:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--target=.pydeps",
            "Markdown==3.11.4",
        ],
        check=True,
    )
    # Python remembers that .pydeps was missing at startup, so make it look again.
    importlib.invalidate_caches()
    import markdown

site = "https://airlock.absmach.eu/"
out = Path("dist")
shutil.rmtree(out, ignore_errors=True)
shutil.copytree("public", out)
layout = Path("layout.html").read_text()


def page(folder, title, content):
    folder.mkdir(parents=True, exist_ok=True)
    slug = folder.relative_to(out).parts
    active = slug[0] if slug else ""
    kind = "docs" if active == "docs" else "product" if active else "home"
    menu = sections.links([("Overview", "/"), *sections.nav])
    current = "docs" if active == "api" else active
    if not current:
        menu = menu.replace('href="/"', 'class="active" href="/"')
    else:
        menu = menu.replace(f'href="/{current}/"', f'class="active" href="/{current}/"')
    description = re.search(r"<p>(.*?)</p>", content, re.DOTALL)
    summary = (
        " ".join(unescape(re.sub("<[^>]+>", "", description[1])).split())
        if description
        else title
    )
    html = layout.replace("{{title}}", title).replace("{{page}}", kind)
    html = html.replace("{{nav}}", menu).replace("{{footer}}", sections.footer())
    html = html.replace("{{description}}", escape(summary[:240]))
    html = html.replace("{{url}}", site + "".join(f"{part}/" for part in slug))
    (folder / "index.html").write_text(html.replace("{{content}}", content))


for slug, (title, render) in sections.pages.items():
    page(out / slug, title, render())


# Keep bookmarks to former pages working in both builds.
for name, target, title in [
    ("project", "about/", "About Airlock"),
    ("developers", "docs/#quick-start", "Airlock quick start"),
    ("gateway", "security/#gateway", "Airlock model gateway"),
]:
    old = out / name
    old.mkdir(exist_ok=True)
    file = target.replace("/", "/index.html", 1)
    (old / "index.html").write_text(
        f'<!doctype html><html lang="en"><title>{title}</title>'
        f'<meta http-equiv="refresh" content="0;url=../{file}">'
        f'<a href="/{target}">{title}</a></html>'
    )

steps = [
    (
        "Open a sandbox",
        "The runner asks your chosen provider for a workspace and tracks the process that owns the session.",
        "Session opened",
    ),
    (
        "Broker a model call",
        "The gateway checks the active attempt and calls the model with a server-side key. The agent receives the response without seeing that key.",
        "Model request allowed",
    ),
    (
        "Check outbound traffic",
        "The proxy rejects a destination outside the allowlist. Your network controls must force traffic through the proxy.",
        "Destination blocked",
    ),
    (
        "Close the session",
        "When the owner exits, the reaper requests cleanup. The host tracks unresolved stops and retries them.",
        "Cleanup requested",
    ),
]
cards = [
    (
        "Kubernetes",
        "kubernetes",
        "Run one Pod per session. Airlock requests Kata Containers by default through the kata-qemu RuntimeClass.",
    ),
    (
        "Firecracker",
        "firecracker",
        "Launch a KVM microVM with its own kernel and optional networking.",
    ),
    (
        "Fly Machines",
        "fly-machines",
        "Create a Machine per session or try the standalone HTTP service preview.",
    ),
    (
        "Northflank",
        "northflank",
        "Provision a service per session on your Northflank infrastructure.",
    ),
    (
        "Custom providers",
        "providers",
        "Connect your own platform through the provider callbacks.",
    ),
    (
        "Local Host",
        "#try-the-library-locally",
        "Run trusted examples as your own user. The Host adapter provides no isolation.",
    ),
]
home = Path("home.html").read_text().replace("{{ledger}}", sections.ledger())
home = home.replace("{{loom}}", sections.loom())
home = home.replace("{{built}}", sections.built())
home = home.replace(
    "{{steps}}",
    "".join(
        f'<div class="step"><button data-status="{status}"><small>0{i}</small>{name}</button><p>{body}</p></div>'
        for i, (name, body, status) in enumerate(steps, 1)
    ),
)
home = home.replace(
    "{{cards}}",
    "".join(
        f'<a href="/docs/{slug}{"" if slug.startswith("#") else "/"}"><small>0{i}</small><div><strong>{name}</strong><p>{body}</p></div><span>↗</span></a>'
        for i, (name, slug, body) in enumerate(cards, 1)
    ),
)
home = re.sub(r"{{mark:(\w+)}}", lambda m: visuals.mark(m[1]), home)
home = home.replace(
    "{{blades}}",
    "".join(
        f'<g transform="rotate({60 * i})"><path d="M0 0 Q-25 -50 0 -105 A105 105 0 0 1 91 -52.5 Q31 -47 0 0"/></g>'
        for i in range(6)
    ),
)
page(out, "Let agents run. Keep control.", home)

guides = {
    "README": "Getting started",
    "ARCHITECTURE": "Threat model",
    "configuration": "Configuration",
    "session-lifecycle": "Session lifecycle",
    "host-ledger": "Host ledger",
    "server": "HTTP server preview",
    "provider-matrix": "Provider matrix",
    "kubernetes": "Kubernetes",
    "firecracker": "Firecracker",
    "fly-machines": "Fly Machines",
    "northflank": "Northflank",
    "providers": "Custom providers",
    "guest-protocol": "Guest protocol",
    "loom-integration": "Loom integration",
    "CONTRIBUTING": "Contributing",
    "SUPPORT": "Support",
    "SECURITY": "Security policy",
    "ROADMAP": "Roadmap",
    "CHANGELOG": "Changelog",
}


def url(key):
    return "/docs/" if key == "README" else f"/docs/{key.lower()}/"


def link(m):
    path, _, anchor = m[1].partition("#")
    if path == "openapi.yaml":
        return 'href="/openapi.yaml"'
    key = "server" if path.endswith("server/README.md") else Path(path).stem
    target = (
        url(key)
        if key in guides
        else "https://github.com/absmach/airlock/blob/main/"
        + ("server/" if path in ("openapi.yaml", "test-upgrade.sh") else "")
        + path.removeprefix("../")
    )
    return 'href="' + target + ("#" + anchor if anchor else "") + '"'


groups = {
    "README": "Essentials",
    "provider-matrix": "Execution providers",
    "guest-protocol": "Integrations",
    "CONTRIBUTING": "About",
}
illustrations = {
    "kubernetes": (
        "Kata Containers is the default",
        visuals.stack("Kubernetes"),
        "Airlock requests kata-qemu by default. Verify the runtime handler on each node pool. Docker is used for local cluster tests and image builds. Airlock has no standalone Docker adapter.",
        "/providers/#runtime",
    ),
    "server": (
        "HTTP service preview",
        '<img src="/http-service.svg" alt="Client, Airlock, Atom, Fly Machine and ledger">',
        "The controller handles tenant requests, calls Atom for access decisions and records session state locally.",
        "/api/",
    ),
    "ARCHITECTURE": (
        "Model credentials",
        '<img src="/model-call.svg" alt="The agent token stops at Airlock. The gateway holds the provider key.">',
        "An agent presents a token for the current attempt. The model gateway checks with your host before forwarding the prompt.",
        "/security/#gateway",
    ),
    "provider-matrix": (
        "Execution providers",
        '<img src="/provider-map.svg" alt="Kubernetes, Firecracker, Fly Machines and Northflank">',
        "Explore the deployment requirements, resource limits and recovery paths for each adapter.",
        "/providers/#compare",
    ),
}
index = []
for key, title in guides.items():
    source = Path(f"docs/{key}.md").read_text()
    md = markdown.Markdown(
        extensions=["tables", "toc", "fenced_code", "sane_lists"],
        extension_configs={"toc": {"toc_depth": "2-3"}},
    )
    html = md.convert(source)
    if key == "ARCHITECTURE":
        html = html.replace(
            "Airlock — architecture", "Airlock overview and threat model", 1
        )
    for part in re.split(r"(?=<h[23] )", html):
        heading = re.match(r'<h[23] id="([^"]+)">(.*?)</h[23]>', part, re.DOTALL)
        dest = url(key) + ("#" + heading[1] if heading else "")
        name = title + (" / " + re.sub("<[^>]+>", "", heading[2]) if heading else "")
        words = " ".join(unescape(re.sub("<[^>]+>", " ", part)).split())
        index.append([dest, unescape(name), words])
    if md.toc_tokens:
        html = html.replace(
            "</h1>",
            f'</h1><details class="outline"><summary>On this page</summary>{md.toc}</details>',
            1,
        )
    html = re.sub(r'href="(?!#|https?:|mailto:)([^"]+)"', link, html)
    html = html.replace("<table>", '<div class="table"><table>').replace(
        "</table>", "</table></div>"
    )
    if key in illustrations:
        heading, visual, note, target = illustrations[key]
        figure = f'<figure class="guide-figure">{visual}<figcaption><strong>{heading}</strong><p>{note}</p><a href="{target}">Explore the diagram →</a></figcaption></figure>'
        html = html.replace("</details>", "</details>" + figure, 1)
    nav = "".join(
        (f"<small>{groups[k]}</small>" if k in groups else "")
        + f'<a href="{url(k)}" class="{"current" if k == key else ""}">{name}</a>'
        for k, name in guides.items()
    )
    rail = (
        f'<aside class="rail" aria-label="On this page"><small>On this page</small>{md.toc}</aside>'
        if md.toc_tokens
        else ""
    )
    keys = list(guides)
    i = keys.index(key)
    previous = f'<a href="{url(keys[i - 1])}">← {guides[keys[i - 1]]}</a>' if i else ""
    following = (
        f'<a href="{url(keys[i + 1])}">{guides[keys[i + 1]]} →</a>'
        if i + 1 < len(keys)
        else ""
    )
    page(
        out / url(key).strip("/"),
        title,
        f"""<div class="wrap manual">
         <aside>
           <div class="label">Documentation</div>
           <button id="find">Search guides <kbd>/</kbd></button>
           <button id="browse" aria-controls="guides" aria-expanded="false">{title} ＋</button>
           <div class="guide-links" id="guides">{nav}</div>
         </aside>
         <dialog aria-label="Search guides">
           <form method="dialog"><input type="search" placeholder="Search guides…" aria-label="Search guides"><button>Close</button></form>
           <div id="results"></div>
         </dialog>
         <script src="/search-index.js" defer></script>
         <article>{html}<div class="pagination">{previous}{following}</div></article>
         {rail}
        </div>""",
    )

(out / "search-index.js").write_text("window.guideIndex = " + json.dumps(index) + ";")


# Version asset URLs by content so browsers never mix old files with new pages.
def version(name):
    file = out / name
    if not file.is_file():
        return name
    return f"{name}?v={hashlib.sha256(file.read_bytes()).hexdigest()[:8]}"


css = out / "site.css"
css.write_text(
    re.sub(r"url\(([\w.-]+)\)", lambda m: f"url({version(m[1])})", css.read_text())
)
for path in out.rglob("*.html"):
    path.write_text(
        re.sub(
            rf'((?:src|srcset|href)="/|content="{site})([\w.-]+\.(?:css|js|svg|webp|png))"',
            lambda m: f'{m[1]}{version(m[2])}"',
            path.read_text(),
        )
    )

# Keep canonical directory URLs for Workers and make a separate file:// preview.
if "--preview" in sys.argv:
    preview = Path("preview")
    shutil.rmtree(preview, ignore_errors=True)
    shutil.copytree(out, preview)
    for path in preview.rglob("*.html"):

        def relative(match, path=path):
            target, _, anchor = match[1].partition("#")
            file = preview / target.lstrip("/")
            if target.endswith("/"):
                file /= "index.html"
            name = (
                os.path.relpath(file, path.parent) if file != path or not anchor else ""
            )
            return '="' + name + ("#" + anchor if anchor else "") + '"'

        path.write_text(re.sub(r'="(/[^"]*)"', relative, path.read_text()))
