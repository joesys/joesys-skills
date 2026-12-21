# The atlas standard

## Decide what is being measured

Start with the map question, the edition date and the source sketch or geography. Use as many plates as the questions require. Maintain a shared place gazetteer and layer keys across them.

| Useful view | Primary question | Avoid confusing |
|---|---|---|
| Political overview | Who claims, governs, extracts or leases? | Revenue rights with territorial title |
| Operational detail | Which routes, garrisons and crossings operate? | A sealed crossing with a destroyed or abandoned town |
| Local plan | Where do transfers, checkpoints, canals or roads meet? | Enlarged channels with accurate widths |
| Campaign | When did forces or hazards move, split or retreat? | Later infrastructure with period positions |
| Survey | What was measured, where and when? | Historical maximum reach with present severity |

Build real coastlines and drainage from appropriate geographic sources when relevant. Preserve attribution, scale, version and exclusions. For invented worlds, label schematic geography and retain the author's sketch or editable vector geometry. Record north or another orientation, units, epoch and projection or schematic status. Never infer political authority from a modern reference border. A route across a watershed or through an impassable barrier needs a crossing or a fictional explanation.

## Plate construction

Use vector geometry and live type for the authoritative plate. Decorative illustration may sit underneath. Keep one top-left drawing space and derive print, screen and hit coordinates from it.

| Default | Specification |
|---|---|
| Canvas | 1800 × 1360 design units, 45:34 ratio. Screen PNG 3600 × 2720. Searchable PDF 1350 × 1020 points at 192 dpi yields the same pixels |
| Left field | x 0–1246. Cream header to y 112, clip geography to y 112–1300, cream source strip below. Green top rule height 7 |
| Legend | x 1246–1800, full-height ink. Text area x 1284–1760, gold index near y 46, thin rule at y 76. Number plates from actual order and count |
| Heading | World, atlas and date near (36,34) in green 16 bold sans. Title near (34,76) in 39 bold serif. Optional 18 italic right-aligned subtitle, omitted if it collides |
| Legend hierarchy | Gold uppercase section labels, warm white keys, cooler secondary explanations. Use 16–20 sans and 23–25 serif subheads. Separate groups with a fine rule |
| Credit line | 15 sans near (36,1329). Include fictional status, source, epoch, orientation, schematic distortions or scale as applicable |

## Colour and marks

- Paper `#fbf6e9`, sea `#dfeced`, ink `#193540`, green `#205f52`, gold `#efc27b`, secondary legend `#c5dade`, rules `#48636d`.
- Territorial ramp includes `#8ec7a6`, `#e6a592`, `#9dbbdf`, `#dfbe72`, `#b7accc`, `#dbceac` and `#c4c98c`. Reserve `#e7dfcc` for an explicitly defined neutral class. Assign hues per world and carry them across views. Distinguish categories using text, boundaries and patterns too.
- Watercourses `#468da6` and lakes `#88bbca`. Reserve `#155884` for active routes or open gates, `#a43c2c` for closures or confirmed clashes, `#007877` for a second movement family, `#763d80` for a hazard outline. Keep important colours semantically consistent.
- Draw the base, political fills clipped to land, boundaries, inland water, hatched rights, dated overlays, routes, point symbols, leaders and labels in a deliberate stack. Reassert waterways if an overlay hides the course. Use translucent fill for current condition and a separate stroke for historical reach. Use diamonds or a distinct mark for new observations. A conjectural path gets a dash and an explicit legend key.
- For operating sectors, pair repeated numbers with different shapes or fills for different posts. A gate can be a square with opening, a closure a crossed square. Put a halo behind labels, use elbow leaders through open space, keep high-priority type at least 15–18 units and move dense details to an inset. Map and legend must agree in both directions.
- Keep a small scale bar only for a calibrated projection at this zoom. Label distortions, direction of travel and whether a border is disputed. If the legend is full, split the question across plates.

## Interactivity

Derive hit targets from the same point coordinates as the marks. For a viewBox W × H, transform a source point (x,y) into (100x/W %,100y/H %) within the **painted map rectangle**. Account for crop, rotation and letterboxing. Place the image and marks in the same pan / zoom transform. For a markup drawing, first register against the dimensions the artist actually saw. Fit at least three non-collinear anchors and test additional landmarks before trusting a distortion or different projection. Keep separate transforms for detail crops.

A symbol, its printed callout and its legend row should reach the same place. Reveal available marks on demand, provide titles and focus feedback and include an equivalent compact place index. Group nearby hits if a larger finger target obscures another mark. Selecting shows the name, status, useful image and a link to the related destination. Support keyboard selection, release after dragging, and return to the previous view. Use a static key that makes sense on paper too.

Inspect the actual exports at page fit and 100%. Check coast clipping, leader crossings, duplicate numbers, ambiguous dyes, sample positions near all edges, callouts at zoom and the smallest labels. Confirm searchable names, plate count and key dates in the PDF, and identical bounds in the raster and interactive versions.
