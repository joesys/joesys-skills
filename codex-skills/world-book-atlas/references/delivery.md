# Build and verify a small world book

Use the project's publisher for existing editions. For a fresh pilot, work from the [example manifest](../assets/example.json). The starter provides a cover, linked sections, reading order, images, interactive maps, a place index, zoom and offline packaging. Full search, saved entries, gallery sequences, real-world projection and large registers need a fuller implementation.

## Try the example

Run from the skill folder (resolved under the collection root), with absolute paths for output in the project. Choose fresh directories. Python 3.10+ uses the standard library (`python3` on Linux/macOS, `python` on Windows). The reader works offline with JavaScript enabled.

```bash
python3 helpers/build.py assets/example.json /project/demo
python3 -m zipfile -e /project/demo.zip /project/extracted
python3 /project/extracted/helpers/build.py /project/extracted/world.json /project/rebuilt
node helpers/proof.cjs /project/extracted/index.html /project/proofs
```

On Windows replace `/project` with a writable path such as `D:/Workspaces/Example` and quote paths with spaces. The proof directory's parent must exist. Open the extracted `index.html` directly. Compare the rebuilt HTML, SVGs and media with the first output. The archive contains editable sources, including the [compiler](../helpers/build.py) and [reader](../assets/reader.html). Edit `world.json`, then rebuild into a new folder. Direct edits to generated SVG or HTML will be lost on rebuild.

The [optional browser proof](../helpers/proof.cjs) uses Node 18+, Playwright and Chrome. It looks for Playwright locally, in global Node modules, or in the Codex runtime cache. Set `CHANNEL` to `msedge` or `bundled` for an installed alternative. Without these tools, run the manual checks and state which exports or tests remain unavailable. The proof produces JPEG layout captures, 2x PNG plates and a searchable PDF of the atlas. Interactions live in the HTML only.

## Author a new manifest

Keep working sources inside the project. Copy the example there as `world.json`. Use UTF-8, plain strings and trusted local media. Replace all sample names, art, geometry and narrative. Each page and map uses a distinct permanent ID starting with a lowercase letter, followed by lowercase letters, digits or hyphens. Reserve `home`. The compiler does no geocoding.

- At the root set `title`, `edition`, `lead`, `start` (page ID), `pages` and optional `maps`. A `cover` page ID can supply the hero image. The default uses the opening page image or a dimmed first map.
- Each page has `id`, `section`, `title`, `status` and `body` (a nonempty list of paragraphs). Optional `quote` and `links` (IDs) follow. Array order controls reading order. Section names form the navigation in order of first use. Reserve `Atlas` for maps.
- Optional `image` uses a path such as `media/harbour.webp` relative to the manifest. Use simple filenames with letters, numbers, underscores, hyphens or dots, and lowercase `png`, `jpg`, `jpeg` or `webp` extensions. Include `alt` and a short `caption`. An enlarged view opens from the figure.
- Each map has `id`, `title`, optional `subtitle`, `section` (a short legend heading), `footer`, `note`, `layers`, optional `labels` and `spots`. Use the [plate geometry](atlas.md). Draw layers back to front. Supply `label` and `path` (SVG path data), optional `fill` and `stroke` as six-digit hex colours, and optional `dash` as a boolean. Omit `fill` for a route or set it to `hatch` for rights. Each layer contributes a key. Combine subpaths with shared meaning.
- Labels are `[x, y, text]` with an optional fourth string `"sea"` for water. Each spot has `title`, `point` `[x, y]`, `label` `[leader end x, y]`, `note` and `to` (page ID). Symbols, numbers, selectable legend rows, the place selector and reverse links derive from this list. Keep at least one spot per plate. Numbering follows list order. Preserve that order across revisions or update related prose. For multi-plate projects keep a central register of IDs and positions before generating these lists.

## Acceptance

1. Check dates, links, access, claims, source credits and uncertainty against the edition. Inspect geography and artwork independently. Follow an example change through every view.
2. Open the unzipped edition away from its source folder with networking disabled. Verify assets, navigation, direct hash links, keyboard operation, enlarged art, Escape, map selection from each control, zoom and return. Test wide and phone layouts. The proof checks map controls and links at 1440 and 375 px and flags overlapping text boxes. It cannot judge leader crossings, trim, contrast, story logic or geographic accuracy.
3. Inspect all exported pages at fit and full size. Verify PDF text selection, plate count, orientation and 3600 × 2720 PNGs. Check archive contents, rebuild and compare. For an external edition remove any confidential material from the source manifest as well as the visible book.
4. Report the entry point, archive, editable source, tests performed and any unresolved issues. Keep local work local unless publication is requested.
