<p align="center">
  <img src=".github/banner.svg" width="640" alt="Airlock. Let agents run. Keep control." />
</p>

<h1 align="center">Airlock website</h1>

<p align="center">
  Product website and developer guides for <a href="https://github.com/absmach/airlock">Airlock</a>,
  the open-source sandbox for AI agents from <a href="https://www.absmach.eu/">Abstract Machines</a>.
</p>

---

A static site built by a small Python script. It has no frontend framework, no
trackers and no third-party requests: fonts, logos and illustrations are all
served from this repository.

## Run it locally

You need Python 3 with pip. `npm` only provides the script names, so there are
no packages to install.

```sh
npm run dev       # build and serve at http://127.0.0.1:4173
npm run preview   # build a copy that opens from disk: preview/index.html
npm test          # build, check every internal link, check the JavaScript (needs Node.js)
```

The first build installs Python-Markdown into `.pydeps/` if it is missing.

## Find your way around

| Path | Contents |
| --- | --- |
| `home.html` | Home page |
| `layout.html` | Header, footer and page shell |
| `sections.py` | Platform, Providers, Security, API and About pages, plus shared sections |
| `visuals.py` | Diagrams and step-by-step request flows |
| `marks.py` | Provider logos as single-colour paths |
| `build.py` | Builds every page, the guides, the search index and redirects into `dist/` |
| `check.py` | Link and fragment checker |
| `docs/` | Guides imported from the Airlock repository |
| `public/` | Styles, script, fonts, images and the OpenAPI file |
| `art-src/` | Original illustrations, before recolouring |
| `tools/recolor.py` | Recolours the illustrations to match the accent |

## Update the guides

Edit guides in the Airlock repository, not here. The current snapshot is from
`absmach/airlock` at `7fec821`, plus a new opening line in its README. With both
repositories checked out side by side:

```sh
cp ../airlock/{README,CONTRIBUTING,SUPPORT,SECURITY,ROADMAP,CHANGELOG}.md docs/
cp ../airlock/docs/*.md docs/
cp ../airlock/server/README.md docs/server.md
cp ../airlock/server/openapi.yaml public/
npm test
```

Add any new guide to the `guides` mapping in `build.py`. Then check the API
examples and version numbers in `sections.py`, and the provider diagrams in
`visuals.py`, against the new snapshot.

## Change the look

- **Colours** are tokens at the top of `public/site.css`. The SVG diagrams in
  `public/` and `layers()` in `sections.py` repeat the accent as hex values.
- **Illustrations** follow the accent. `python3 tools/recolor.py [degrees]`
  shifts the originals from `art-src/` into `public/`
  and makes their black background transparent. It needs Pillow and
  NumPy. The default of 23° turns the original orange into amber.
- **The link preview** shown in Slack and social posts is `public/card.png`. Edit
  `tools/card.html` and save a 1200 × 630 screenshot of it over that file.
- **Motion** is skipped for visitors who prefer reduced motion. Keep it that way.
- **Copy** says what Airlock does, not what it is written in. The session,
  gateway and ledger demos are simulations and are labelled as examples.

## Deploy

`wrangler.jsonc` configures Cloudflare Workers to serve `dist/`:

```sh
npm run build
npx wrangler deploy
```

The build adds a content hash to every asset address, so browsers fetch a file
again only when it changes.

## Licences

Airlock and the imported guides are under the [Apache License 2.0](public/LICENSE).
Geist and Geist Mono are under the [SIL Open Font License](public/Geist-License.txt).
Provider and product logos belong to their owners.
