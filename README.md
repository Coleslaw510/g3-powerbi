# G3 Dashboard — Power BI Project

A fully automated Power BI version of the `g3-dashboard` HTML reports: Status of
Funds, Spend Plans, Unliquidated commitments, and the IDT / AT / Schools / Mob
program pages. Drop the same GFEBS exports into one folder, hit Refresh, and the
report rebuilds itself.

This is a **PBIP** (Power BI Project): a text-based report and semantic model
that live in git and can be deployed, rather than a `.pbix` binary.

## Download

**[coleslaw510.github.io/g3-powerbi](https://coleslaw510.github.io/g3-powerbi/)** — the
download page. One button, always the current build.

The button opens an **installer** rather than a zip: you pick an empty folder and
the page writes the project into it file by file, through the browser's File
System Access API. That is deliberate — networks that block compressed downloads
have nothing to block, because no archive is ever transferred. Edge or Chrome
only; Firefox and Safari cannot write folders.

If zips are allowed where you are, there is also
[g3-powerbi.zip](https://coleslaw510.github.io/g3-powerbi/g3-powerbi.zip). Both
are rebuilt on every push and served from the same site, so a link never goes
stale and never needs to be re-sent.

There is no `.pbix`. A `.pbix` can only be written by Power BI Desktop, so the
project ships as a PBIP — the same report, as text. Open it once and
*File → Save As* gives you a `.pbix` if you would rather carry one file around.

![All eight pages](docs/preview.png)

## Quick start

1. Put your exports in a folder — the five reports the HTML dashboard reads:
   *G3 Master Key*, *Status of Funds export*, *Checkbook Drill Down -
   Commitments*, *FMZ3 Unliquidated*, *G3 Spend Plan*.
2. Open `G3 Dashboard.pbip` in Power BI Desktop.
3. **Transform data → Manage parameters → `SourceFolder`** → point it at that
   folder. Refresh.

`sample-data/` holds the fictional workbooks from the HTML repo, so you can try
it before pointing at real data.

## What is here

```
G3 Dashboard.pbip              entry point
G3 Dashboard.Report/           report definition (pages, visuals, theme)
G3 Dashboard.SemanticModel/    model definition (TMDL: tables, DAX, relationships)
tools/                         the generator — this is the source of truth
docs/                          data guide, HTML-to-Power BI mapping, layout previews
sample-data/                   fictional workbooks for a dry run
schemas/                       vendored Microsoft PBIR JSON schemas, for validation
```

`G3 Dashboard.Report/` and `G3 Dashboard.SemanticModel/` are **generated**.
Edit the Python under `tools/` and rebuild; hand edits to the JSON or TMDL will
be overwritten.

```bash
python3 tools/build.py           # regenerate the project
python3 tools/build.py --check   # regenerate, then validate
python3 tools/preview.py         # render docs/preview-*.png from the layout
```

Building needs only Python 3. Validating needs `jsonschema`
(`python3 -m venv .venv && .venv/bin/pip install jsonschema`).

## Pages

| Page | What it answers |
| --- | --- |
| Home | Funding level, execution, balance, and execution by account |
| Status of Funds | Execution against TDP / AFP / Allotment, by account and month |
| Spend Plans | Plan against actual through the latest month with data |
| Unliquidated | Open commitments aged from the posting date |
| IDT, AT, Schools, Mob | One page per program, filtered to that program's accounts |

A **Funding view** slicer on the left of each execution page switches between
TDP, AFP and Allotment. TDP counts commitments as well as obligations and
disbursements; AFP and Allotment count only obligations and disbursements. That
is the same rule the HTML dashboard uses.

## How the automation works

The model does not care what the files are called. Each workbook is opened, each
worksheet's header row is read, and the sheet is tagged with the report it looks
like — so a renamed or re-exported file still lands in the right table. Missing
files and missing columns degrade to empty tables instead of failing the
refresh. See [docs/DATA.md](docs/DATA.md) for the details, including how to
point at SharePoint instead of a local folder.

## Relationship to the HTML dashboard

Same numbers, same visual language — Segoe UI, the same colour series, white
cards on a light grey field, 12 px radii. What changes is the plumbing: no build
step, no `build.py`, no GitHub Pages. Power BI refreshes on a schedule and the
report is shared through the workspace.

[docs/G3-MAPPING.md](docs/G3-MAPPING.md) maps each HTML page and feature to its
Power BI equivalent, including the handful of things Power BI does differently.
