"""Stage the project for the zip-free installer and build its page.

    from install_page import stage, page
    manifest, total = stage("_site")
    html = page(css, manifest, total, "abc1234")

Why this exists: corporate networks routinely block .zip downloads. A PBIP is a
folder of text files, so there is nothing a zip is actually needed for — the
page fetches each file on its own and writes it into a directory the user
picks, through the File System Access API. No archive ever crosses the wire,
so nothing for a proxy to object to.
"""

import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# What Power BI Desktop actually needs, plus the two docs worth reading and the
# fictional exports to test a refresh against. tools/, schemas/ and .github/
# are build machinery and stay behind.
INCLUDE = [
    "G3 Dashboard.pbip",
    "G3 Dashboard.Report",
    "G3 Dashboard.SemanticModel",
    "sample-data",
    "docs/DATA.md",
    "docs/G3-MAPPING.md",
    "README.md",
]


def stage(out_dir):
    """Copy the needed files into <out>/project and return (manifest, bytes)."""
    dest_root = os.path.join(out_dir, "project")
    if os.path.isdir(dest_root):
        shutil.rmtree(dest_root)

    manifest = []
    for item in INCLUDE:
        src = os.path.join(ROOT, item)
        if os.path.isdir(src):
            for base, dirs, files in os.walk(src):
                dirs.sort()
                for name in sorted(files):
                    full = os.path.join(base, name)
                    rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                    manifest.append({"p": rel, "n": os.path.getsize(full)})
        elif os.path.exists(src):
            manifest.append({"p": item, "n": os.path.getsize(src)})
        else:
            raise SystemExit(f"install: missing {item}")

    for entry in manifest:
        src = os.path.join(ROOT, entry["p"])
        tgt = os.path.join(dest_root, entry["p"])
        os.makedirs(os.path.dirname(tgt), exist_ok=True)
        shutil.copyfile(src, tgt)

    manifest.sort(key=lambda e: e["p"])
    return manifest, sum(e["n"] for e in manifest)


def human_size(n):
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{max(1, round(n / 1024))} KB"


SCRIPT = r"""
const MANIFEST = window.MANIFEST || [];
const $ = (id) => document.getElementById(id);
const WAITS = [0, 400, 1200, 3000];
let busy = false;

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function say(text, cls) {
  const el = $('status');
  el.textContent = text;
  el.className = 'meta' + (cls ? ' ' + cls : '');
}

function progress(done, of) {
  $('wrap').hidden = false;
  $('bar').style.width = (of ? (done / of) * 100 : 0) + '%';
}

/* Pages sits behind a CDN, and 175 rapid requests occasionally earn a 503 or a
   dropped connection. A missing file means a project that will not open, so
   every fetch gets a few attempts with a widening gap before it is called a
   failure. */
async function fetchFile(path) {
  let last = 'failed';
  for (const ms of WAITS) {
    if (ms) await wait(ms);
    try {
      const res = await fetch('project/' + encodeURI(path), {cache: 'no-store'});
      if (res.ok) return await res.blob();
      last = 'HTTP ' + res.status;
      if (res.status !== 429 && res.status < 500) break;  /* 404 will not heal */
    } catch (err) {
      last = err && err.message ? err.message : String(err);
    }
  }
  throw new Error(last);
}

async function put(root, entry) {
  const parts = entry.p.split('/');
  let dir = root;
  for (const seg of parts.slice(0, -1)) {
    dir = await dir.getDirectoryHandle(seg, {create: true});
  }
  const handle = await dir.getFileHandle(parts[parts.length - 1], {create: true});
  const writable = await handle.createWritable();
  await writable.write(await fetchFile(entry.p));
  await writable.close();
}

/* Walks the entries and writes each into `root`, creating folders as it goes.
   `root` is either a real FileSystemDirectoryHandle or the mock below. */
async function writeAll(root, entries, onStep) {
  const failed = [];
  let done = 0;
  for (const entry of entries) {
    try {
      await put(root, entry);
    } catch (err) {
      failed.push({entry: entry, why: err && err.message ? err.message : String(err)});
    }
    done += 1;
    if (onStep) onStep(done, failed);
  }
  return failed;
}

/* Used by ?selftest=1: a directory handle that keeps files in a Map, so the
   fetch-and-write path can be checked without a folder picker. */
function mockRoot() {
  const written = new Map();
  const node = (path) => ({
    async getDirectoryHandle(name) {
      return node(path ? path + '/' + name : name);
    },
    async getFileHandle(name) {
      const full = path ? path + '/' + name : name;
      return {
        async createWritable() {
          let size = 0;
          return {
            async write(blob) { size = blob.size; },
            async close() { written.set(full, size); }
          };
        }
      };
    }
  });
  return {root: node(''), written};
}

async function selftest() {
  const {root, written} = mockRoot();
  let failed = await writeAll(root, MANIFEST);
  if (failed.length) {
    failed = await writeAll(root, failed.map((f) => f.entry));
  }
  const bytes = [...written.values()].reduce((a, b) => a + b, 0);
  const ok = failed.length === 0 && written.size === MANIFEST.length;
  const report = (ok ? 'SELFTEST OK ' : 'SELFTEST FAIL ') +
    written.size + ' files, ' + bytes + ' bytes, ' + failed.length + ' failed' +
    (failed.length ? ' :: ' + failed.slice(0, 3).map((f) => f.entry.p + ' ' + f.why).join(' | ') : '');
  document.title = report;
  say(report);
  document.body.setAttribute('data-selftest', report);
}

async function run() {
  if (busy) return;
  if (!window.showDirectoryPicker) {
    say('This browser cannot write folders. Open this page in Microsoft Edge or Google Chrome.', 'bad');
    return;
  }
  let root;
  try {
    root = await window.showDirectoryPicker({id: 'g3-powerbi', mode: 'readwrite'});
  } catch (err) {
    if (err && err.name === 'AbortError') { say('Cancelled — nothing was written.'); return; }
    say('Could not open that folder: ' + (err && err.message ? err.message : err), 'bad');
    return;
  }

  busy = true;
  $('go').disabled = true;
  say('Writing ' + MANIFEST.length + ' files…');
  progress(0, MANIFEST.length);

  const step = (done) => {
    progress(done, MANIFEST.length);
    if (done % 10 === 0) say('Writing… ' + done + ' of ' + MANIFEST.length);
  };

  let failed = await writeAll(root, MANIFEST, step);
  if (failed.length) {
    say('Retrying ' + failed.length + ' file' + (failed.length === 1 ? '' : 's') + '…');
    failed = await writeAll(root, failed.map((f) => f.entry), step);
  }

  busy = false;
  $('go').disabled = false;
  if (failed.length) {
    say(failed.length + ' file' + (failed.length === 1 ? '' : 's') +
        ' could not be written — ' + failed[0].entry.p + ' (' + failed[0].why + '). Run it again; ' +
        'the rest is already in place.', 'bad');
    return;
  }
  $('done').hidden = false;
  say('Done — ' + MANIFEST.length + ' files written.', 'good');
}

window.addEventListener('DOMContentLoaded', () => {
  $('count').textContent = MANIFEST.length + ' files, ' + __SIZE__;
  $('go').addEventListener('click', run);
  if (new URLSearchParams(location.search).has('selftest')) selftest();
});
"""


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Install the G3 project</title>
<meta name="description" content="Write the G3 Dashboard Power BI project into a folder you choose — no zip, nothing to unzip.">
<meta name="theme-color" content="__NAVY__">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%231E3A8A'/><text x='16' y='22' font-family='Segoe UI,sans-serif' font-size='13' font-weight='700' fill='white' text-anchor='middle'>G3</text></svg>">
<style>__CSS__
.bar-wrap{height:6px;background:__PANEL2__;border-radius:999px;overflow:hidden;margin:18px 0 10px}
.bar{height:100%;width:0;background:__NAVY__;border-radius:999px;transition:width .12s linear}
.good{color:#047857;font-weight:600}
.bad{color:#B91C1C;font-weight:600}
button.btn{font-family:inherit;cursor:pointer}
button.btn[disabled]{opacity:.55;cursor:default}
.done{border:1px solid #BBF7D0;background:#ECFDF3;border-radius:10px;padding:14px 16px;margin-top:18px}
.done b{color:#047857}
.done p{margin:4px 0 0;font-size:13.5px;color:__MUTED__}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:720px){.two{grid-template-columns:1fr}}
.two .card{padding:18px 20px}
.two h3{margin:0 0 6px;font-size:13px}
.two p{margin:0;font-size:13.5px;color:__MUTED__}
</style>
</head>
<body>
<div class="wrap">

  <header class="top">
    <div class="brand"><span class="mark">G3</span><span class="sub">RESOURCE MGMT</span></div>
    <span class="pill">No zip</span>
  </header>

  <section class="card hero">
    <h1>Install the project</h1>
    <p class="lede">Pick an empty folder and the browser writes the project into it, one file at a time.
      Nothing is compressed and nothing is unzipped, so a network that blocks .zip downloads has
      nothing to block.</p>
    <div class="actions">
      <button class="btn primary" id="go" type="button">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
             stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
        </svg>
        Choose folder and install
      </button>
      <a class="btn ghost" href="index.html">Back</a>
    </div>
    <div id="wrap" hidden><div class="bar-wrap"><div class="bar" id="bar"></div></div></div>
    <p class="meta" id="status">Ready — <span id="count">…</span></p>
    <div class="done" id="done" hidden>
      <b>Installed.</b>
      <p>Open <code>G3 Dashboard.pbip</code> in the folder you chose. Power BI Desktop opens it as a
         project; set <code>SourceFolder</code> under Manage parameters, then Refresh.</p>
    </div>
  </section>

  <section class="two">
    <div class="card">
      <h3>Needs Edge or Chrome</h3>
      <p>Writing a folder is a browser feature. Edge and Chrome have it; Firefox and Safari do not.
         If you are stuck on one of those, the .zip on the main page still works anywhere the
         download is allowed.</p>
    </div>
    <div class="card">
      <h3>What gets written</h3>
      <p>The project, the sample exports to test a refresh against, and the two guides. The build
         scripts and schemas stay on GitHub — Desktop does not need them.</p>
    </div>
  </section>

  <footer>
    Built for the G3 resource management workflow.<br>
    <a href="__REPO__">Source and history</a> ·
    <a href="index.html">Download page</a>
  </footer>

</div>
<script>window.MANIFEST = __MANIFEST__;</script>
<script>__SCRIPT__</script>
</body>
</html>
"""


def page(css, tokens, manifest, sha):
    script = SCRIPT.replace("__SIZE__", json.dumps(human_size(sum(e["n"] for e in manifest))))
    html = (
        PAGE.replace("__CSS__", css)
        .replace("__NAVY__", tokens["navy"])
        .replace("__PANEL2__", tokens["panel2"])
        .replace("__MUTED__", tokens["muted"])
        .replace("__REPO__", "https://github.com/Coleslaw510/g3-powerbi")
        .replace("__MANIFEST__", json.dumps(manifest, separators=(",", ":")))
        .replace("__SCRIPT__", script)
    )
    return html.replace("</head>", f'<meta name="build" content="{sha[:7]}">\n</head>')
