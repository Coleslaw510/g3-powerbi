# Can the HTML dashboard read from Power BI?

Short answer: yes, but not by opening the `.pbix` and not by calling Power BI
from the page itself. There is one pattern that works inside a locked-down
government tenant without an app registration or a server, and it is the one
recommended below.

## What does not work

**Reading the `.pbix`.** A `.pbix` is a file that only Power BI Desktop opens.
There is no API, no JavaScript interface, and nothing in the browser that can
read it. If the file sits in your workspace, the browser still cannot see it.

**Calling the Power BI REST API from the page.** The API exists and it will
return query results as JSON (`POST /datasets/{id}/executeQueries` with a DAX
query), but it sends no CORS headers, so a page served from anywhere else
cannot call it. Every working example you will find is server-side. The
sovereign-cloud endpoints also differ from the public docs — GCC uses
`api.powerbigov.us`, GCC High and DoD use `api.mil.powerbigov.us` — so a
commercial sample URL will not work as-is.

**Publish to web.** It is disabled or prohibited in these tenants, correctly,
and it would expose the data publicly.

## Pattern 1 — a snapshot file written on a schedule (recommended)

Power BI keeps the model and the refresh. A Power Automate flow runs after each
refresh, asks the dataset one question, and writes the answer to a JSON file in
a SharePoint library. The HTML fetches that one file.

```
GFEBS exports ──► Power BI dataset (scheduled refresh)
                        │
                        │  Power Automate: Run a query against a dataset
                        ▼
              dashboard.json  (SharePoint library)
                        │
                        ▼
                 HTML dashboard (fetch)
```

Why this survives turnover: the flow, the dataset and the JSON file all live in
a shared site, not on someone's laptop. Nobody has to remember to run anything,
and nobody has to be told where the numbers come from — the page fetches a file
that a scheduled flow rewrites.

What it costs: the page is as fresh as the schedule. Hourly is easy, five
minutes is possible, real-time is not. For a resource dashboard that is almost
always fine.

What the HTML change looks like: the dashboard already loads and joins five
workbooks in the browser. Replace that with one `fetch('dashboard.json')` and a
small adapter that maps the snapshot to the shapes the charts already expect.
All the design work stays; only the data layer changes.

Two gates to check first:

1. **Licensing.** Power Automate is included with most M365 plans; the Power BI
   action needs the flow owner to have Build permission on the dataset, which
   comes with Pro or a workspace role.
2. **A tenant setting.** *Dataset Execute Queries REST API* has to be on. It
   usually is, but an admin can turn it off, and in GCC it is worth confirming
   before building anything.

## Pattern 2 — a server-side proxy

If you need the page to be live rather than scheduled, put a small service in
front of the API: it holds the credential, calls `executeQueries`, and returns
JSON to the page with CORS allowed. This is the only way to get true live data
into a browser page.

It needs an app registration, an admin consent, and somewhere to run the
service. In this environment that is a project, not an afternoon, and it is one
more thing that breaks when the person who built it leaves. Worth it only if
the schedule in Pattern 1 genuinely cannot work.

## Pattern 3 — one source, two readers

The simplest thing that removes the drift problem: stop having the HTML own its
own copy of the data. Put the exports in one SharePoint folder, point Power BI
at that folder, and point the HTML at the same folder. Both read the same
files, so they cannot disagree about the inputs.

The catch is that they can still disagree about the arithmetic, because the DAX
and the JavaScript are two separate implementations. Pattern 1 removes that
risk; Pattern 3 only narrows it. If the numbers must match exactly, the HTML
has to read what Power BI computed, which means Pattern 1.

## Recommendation

Build Pattern 1, and keep the current Power BI report as the fallback view — it
is the approved path, it is what an auditor will ask to see, and if the flow
ever breaks the report still works.

Sequence:

1. Confirm the two gates above with whoever administers the tenant.
2. Add the export to the Power BI project: one DAX query per page, or one wide
   query that returns everything the pages need.
3. Build the flow: refresh → query → write `dashboard.json` → done.
4. Add the adapter to the HTML and keep the old loader behind a flag until the
   numbers match.
5. Put the flow, the site and a one-page README under a shared mailbox so the
   next person inherits a working system rather than a folder of scripts.
