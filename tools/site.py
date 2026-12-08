"""Generate the GitHub Pages download page.

    python3 tools/site.py --out _site --sha abc1234 --bytes 659164

Produces `_site/index.html`, a single self-contained page in the same visual
language as the dashboards: Segoe UI, white cards on a light grey field, the
G3 navy and accent blue. The zip and the preview image are copied in beside it
by the deploy workflow, so the download button is a plain relative link.
"""

import argparse
import datetime
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import theme
import install_page

T = theme.TOKENS

REPO = "https://github.com/Coleslaw510/g3-powerbi"
HTML_DASHBOARD = "https://coleslaw510.github.io/g3-dashboard/"

PAGES = [
    ("Home", "Funding level, execution, balance, and execution by account."),
    ("Status of Funds", "Execution against TDP, AFP or Allotment, by account and month."),
    ("Spend Plans", "Plan against actual through the latest month with data."),
    ("Unliquidated", "Open commitments aged from the posting date."),
    ("IDT / AT / Schools / Mob", "One page per program, filtered to that program's accounts."),
]

STEPS = [
    ("Install it", "Click <b>Install the project</b>, pick an empty folder, and wait for the bar to finish. No zip, nothing to unzip."),
    ("Open the project", "Double-click <code>G3 Dashboard.pbip</code>. Power BI Desktop opens it as a project, not a .pbix."),
    ("Point it at your data", "Transform data &rarr; Manage parameters &rarr; <code>SourceFolder</code> &rarr; the folder with your GFEBS exports."),
    ("Refresh", "Everything populates. Set a scheduled refresh in the workspace and it stays current."),
]

CSS = f"""
*,*::before,*::after{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%}}
body{{
  margin:0;background:{T['bg']};color:{T['text']};
  font-family:"Segoe UI",-apple-system,BlinkMacSystemFont,"SF Pro Text",Roboto,Helvetica,Arial,sans-serif;
  font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased;
}}
.wrap{{max-width:940px;margin:0 auto;padding:28px 20px 64px}}
a{{color:{T['accent']};text-decoration:none}}
a:hover{{text-decoration:underline}}
code{{
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;
  background:{T['panel2']};border:1px solid {T['line2']};border-radius:5px;padding:1px 5px;
}}
.card{{
  background:{T['panel']};border:1px solid {T['line']};border-radius:14px;
  box-shadow:0 1px 2px rgba(15,23,42,.04),0 8px 24px -16px rgba(15,23,42,.18);
}}

/* header */
.top{{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:22px}}
.brand{{display:flex;align-items:baseline;gap:10px}}
.mark{{font-size:24px;font-weight:700;color:{T['navy']};letter-spacing:-.02em}}
.sub{{font-size:9px;font-weight:700;letter-spacing:.14em;color:{T['soft']}}}
.pill{{
  font-size:11px;font-weight:600;color:{T['good']};background:#ECFDF3;
  border:1px solid #BBF7D0;border-radius:999px;padding:4px 11px;white-space:nowrap;
}}

/* hero */
.hero{{padding:32px 30px 28px;margin-bottom:16px}}
h1{{margin:0 0 10px;font-size:31px;line-height:1.15;letter-spacing:-.025em;font-weight:700}}
.lede{{margin:0 0 24px;color:{T['muted']};font-size:16px;max-width:60ch}}
.actions{{display:flex;flex-wrap:wrap;gap:11px;align-items:center}}
.btn{{
  display:inline-flex;align-items:center;gap:9px;border-radius:10px;
  padding:13px 22px;font-size:15px;font-weight:600;border:1px solid transparent;
  transition:transform .08s ease,box-shadow .15s ease,background .15s ease;
}}
.btn:hover{{text-decoration:none}}
.btn:active{{transform:translateY(1px)}}
.primary{{background:{T['navy']};color:#fff;box-shadow:0 2px 10px -2px rgba(30,58,138,.5)}}
.primary:hover{{background:{T['accent2']};box-shadow:0 4px 16px -3px rgba(37,99,235,.55)}}
.ghost{{background:{T['panel']};color:{T['text']};border-color:{T['line']}}}
.ghost:hover{{background:{T['panel2']};border-color:{T['soft']}}}
.btn svg{{width:18px;height:18px;flex:none}}
.meta{{margin:16px 0 0;font-size:12.5px;color:{T['soft']}}}
.meta b{{color:{T['muted']};font-weight:600}}

/* grids */
.grid{{display:grid;gap:12px;margin-bottom:16px}}
.g3{{grid-template-columns:repeat(3,1fr)}}
.g2{{grid-template-columns:1.15fr .85fr}}
.tile{{padding:18px 20px}}
.tile h3{{margin:0 0 6px;font-size:13px;font-weight:700;letter-spacing:.01em}}
.tile p{{margin:0;font-size:13.5px;color:{T['muted']}}}
.tile .big{{font-size:26px;font-weight:700;color:{T['navy']};letter-spacing:-.02em;line-height:1.1}}

/* sections */
.sec{{padding:22px 24px;margin-bottom:16px}}
.sec h2{{margin:0 0 4px;font-size:16px;font-weight:700;letter-spacing:-.01em}}
.sec .hint{{margin:0 0 18px;font-size:13px;color:{T['soft']}}}

ol.steps{{margin:0;padding:0;list-style:none;counter-reset:s}}
ol.steps li{{
  counter-increment:s;position:relative;padding:0 0 16px 42px;font-size:14px;color:{T['muted']};
}}
ol.steps li:last-child{{padding-bottom:0}}
ol.steps li::before{{
  content:counter(s);position:absolute;left:0;top:-1px;width:26px;height:26px;
  display:grid;place-items:center;border-radius:8px;background:{T['panel2']};
  border:1px solid {T['line']};color:{T['navy']};font-size:12.5px;font-weight:700;
}}
ol.steps b{{display:block;color:{T['text']};font-size:14.5px;font-weight:600;margin-bottom:1px}}

/* page list */
ul.pages{{margin:0;padding:0;list-style:none;display:grid;gap:9px}}
ul.pages li{{display:flex;gap:10px;align-items:baseline;font-size:13.5px;color:{T['muted']}}}
ul.pages .n{{flex:none;width:5px;height:5px;border-radius:50%;background:{T['accent']};margin-top:7px}}
ul.pages b{{color:{T['text']};font-weight:600}}

.shot{{padding:0;overflow:hidden}}
.shot img{{display:block;width:100%;height:auto}}
.shot .cap{{padding:11px 18px;font-size:12px;color:{T['soft']};border-top:1px solid {T['line2']}}}

footer{{margin-top:26px;font-size:12.5px;color:{T['soft']};text-align:center;line-height:1.7}}
footer a{{color:{T['muted']}}}

@media (max-width:760px){{
  .wrap{{padding:20px 14px 48px}}
  .hero{{padding:24px 20px}}
  h1{{font-size:25px}}
  .lede{{font-size:15px}}
  .g3,.g2{{grid-template-columns:1fr}}
  .btn{{width:100%;justify-content:center}}
  .sec{{padding:18px 18px}}
}}
"""


def human_size(n):
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{max(1, round(n / 1024))} KB"


def build(sha, size_bytes, count=0, total_bytes=0, built_at=None):
    short = sha[:7] if sha and sha != "dev" else "dev"
    when = built_at or datetime.date.today().strftime("%d %b %Y")
    stamp = f"{when} · {short}" if short != "dev" else "local build"
    pages = "\n".join(
        f'        <li><span class="n"></span><span><b>{name}</b> — {desc}</span></li>'
        for name, desc in PAGES
    )
    steps = "\n".join(
        f'        <li><b>{title}</b>{body}</li>' for title, body in STEPS
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>G3 Dashboard — Power BI Project</title>
<meta name="description" content="Download the G3 Dashboard as a Power BI Project: Status of Funds, Spend Plans, Unliquidated and four program pages, built to refresh itself.">
<meta name="theme-color" content="{T['navy']}">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%231E3A8A'/><text x='16' y='22' font-family='Segoe UI,sans-serif' font-size='13' font-weight='700' fill='white' text-anchor='middle'>G3</text></svg>">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">

  <header class="top">
    <div class="brand"><span class="mark">G3</span><span class="sub">RESOURCE MGMT</span></div>
    <span class="pill">Latest build</span>
  </header>

  <section class="card hero">
    <h1>G3 Dashboard for Power BI</h1>
    <p class="lede">Status of Funds, Spend Plans, Unliquidated and the four program pages — as a
      Power BI Project that reads your GFEBS exports and refreshes itself.</p>
    <div class="actions">
      <a class="btn primary" href="install.html">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
        </svg>
        Install the project
      </a>
      <a class="btn ghost" href="g3-powerbi.zip?v={short}" download>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
          <path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>
        </svg>
        Download .zip
      </a>
    </div>
    <p class="meta"><b>No zip needed</b> · {count} files · {human_size(total_bytes)} ·
       or {human_size(size_bytes)} zipped · 8 pages · built {stamp}</p>
  </section>

  <section class="grid g3">
    <div class="card tile">
      <h3>The project</h3>
      <p>A PBIP: report and semantic model as text, not a .pbix binary. Install it into a folder
         and open <code>G3 Dashboard.pbip</code>.</p>
    </div>
    <div class="card tile">
      <h3>The data</h3>
      <p>One folder in. Sheets are recognised by their header row, so a renamed export
         still lands in the right table.</p>
    </div>
    <div class="card tile">
      <h3>The build</h3>
      <p>Regenerated from source on every push and checked against Microsoft's PBIR
         schemas before it publishes.</p>
    </div>
  </section>

  <section class="card sec">
    <h2>First run</h2>
    <p class="hint">About five minutes, mostly waiting for Power BI Desktop to open.</p>
    <ol class="steps">
{steps}
    </ol>
  </section>

  <section class="card sec">
    <h2>What's in it</h2>
    <p class="hint">Same numbers as the HTML dashboard, same visual language.</p>
    <ul class="pages">
{pages}
    </ul>
  </section>

  <section class="card shot">
    <img src="preview.png" alt="The eight report pages: Home, Status of Funds, Spend Plans, Unliquidated, IDT, AT, Schools and Mob.">
    <div class="cap">All eight pages. The left rail is a page navigator; the Funding view slicer switches TDP, AFP and Allotment.</div>
  </section>

  <footer>
    Built for the G3 resource management workflow.<br>
    <a href="{REPO}">Source and history</a> ·
    <a href="{REPO}/blob/main/docs/DATA.md">Data guide</a> ·
    <a href="{HTML_DASHBOARD}">The original HTML dashboard</a>
  </footer>

</div>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="_site")
    ap.add_argument("--sha", default="dev")
    ap.add_argument("--bytes", type=int, default=0)
    ap.add_argument("--zip", default=None, help="zip to copy beside the page")
    ap.add_argument("--preview", default=None, help="preview image to copy in")
    args = ap.parse_args()

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)

    size = args.bytes
    if args.zip and os.path.exists(args.zip):
        if not size:
            size = os.path.getsize(args.zip)
        shutil.copyfile(args.zip, os.path.join(out, "g3-powerbi.zip"))

    preview = args.preview or os.path.join(ROOT, "docs", "preview.png")
    if os.path.exists(preview):
        shutil.copyfile(preview, os.path.join(out, "preview.png"))

    manifest, total = install_page.stage(out)
    with open(os.path.join(out, "install.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(install_page.page(CSS, T, manifest, args.sha))

    page = build(args.sha, size, len(manifest), total)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(page)

    # Stop Pages running the output through Jekyll.
    open(os.path.join(out, ".nojekyll"), "w").close()

    print(f"site: {out} ({len(manifest)} files, {human_size(total)} to install; "
          f"{human_size(size) if size else 'no zip'}; sha {args.sha[:7]})")


if __name__ == "__main__":
    main()
