# Test the pipeline: Power BI → JSON → HTML

A small end-to-end test with one table and one query, so you find out whether
the mechanism works before investing in the real model. Budget an hour.

```
one Excel export → Power BI table → published dataset
                                          │
                        Power Automate: refresh, query, write
                                          ▼
                        dashboard.json  (SharePoint library)
                                          │
                                          ▼
                        test/harness.html  (drop the file in)
```

## Before you start

- A Power BI Pro (or Premium Per User) licence — publishing to a workspace
  requires one.
- Power Automate. Included with most M365 plans; in GCC the portal is
  `flow.microsoft.us` rather than `make.powerautomate.com`.
- A SharePoint site with a library you can write to.

## Part 1 — the small model

**Do you need to put the data on a table?** Yes, but that is not extra work: a
Power BI model *is* a set of tables, and the query API can only read tables — it
cannot read "the report". One flat table is the entire requirement. You do not
need relationships, and you do not need measures, because the DAX in the flow
does the summing.

1. Power BI Desktop → **Get data → Excel workbook** → pick one export (the
   sample `Status of Funds export.xlsx` works, or any single sheet of your own).
2. In Power Query, get it flat: one row per line item, header row on top.
   Remove the title rows above the header, and **Use First Row as Headers**.
3. **Close & Apply.**
4. In the Fields pane, right-click the table → **Rename** → `TestData`.
5. Rename the three columns you care about so they contain no spaces:
   `Account`, `Program`, `Amount`. Spaces are legal but you would have to
   bracket them in every DAX expression and the JSON keys get uglier.
6. **File → Save as** → `G3 Test.pbix`.
7. **Home → Publish** → choose your workspace.

## Part 2 — confirm the dataset

8. Open the workspace in the Power BI service and find `G3 Test`.
9. Hover the dataset → **Refresh now**. It must succeed; the flow is worthless
   if the dataset is stale or the credentials expired.
10. Note the workspace name and the dataset name exactly — the flow asks for
    both by name.

## Part 3 — the flow

11. Power Automate → **Create → Scheduled cloud flow** → name it `G3 snapshot`
    → repeat every 1 hour → **Create**.
12. *(Optional)* **Power BI → Refresh a dataset** → your workspace, `G3 Test`.
    Skip it while testing if the dataset is already fresh.
13. **Power BI → Run a query against a dataset** → same workspace and dataset.
    In **Query**, paste:

    ```
    EVALUATE
    SUMMARIZECOLUMNS(
        TestData[Account],
        TestData[Program],
        "Amount", SUM(TestData[Amount])
    )
    ```

    The query must start with `EVALUATE`, and the table name must match the
    Fields pane exactly.

14. **SharePoint → Create file** → Site address, Folder path
    `/Shared Documents/g3`, File name `dashboard.json`, File content: click the
    field and pick **Body** from the dynamic content of step 13.
15. **Save**, then **Test → Run** manually.
16. Open the file in SharePoint. It should contain
    `{"firstTableRows":[{"Account":"...","Program":"...","Amount":123.4}]}`.

    To avoid SharePoint while testing, swap step 14 for **Office 365 Outlook →
    Send an email** with the Body as an attachment, and mail it to yourself.

## Part 4 — check it against the HTML

17. Download `dashboard.json`.
18. Open `test/harness.html` and drop the file in (or use **Open**).
19. It reports how many rows and columns arrived, which columns it read as text
    and which as numbers, and draws the bars. If a column that should be a
    number shows as `text`, the export has a stray character in it — a space, a
    dash, or a `$` in the wrong place.

## What "passing" looks like

- The total in the harness matches the total in the Power BI report, to the
  cent. If it does not, the two are summing different things and the whole
  approach is pointless.
- The row count matches the table in Desktop.
- Running the flow twice does not double anything — the file is overwritten.

## When it breaks

| Symptom | Cause |
| --- | --- |
| "Run a query against a dataset" is missing from the picker | No Build permission on the dataset. You need Pro plus Member/Contributor on the workspace, or the dataset shared with Build. |
| 403 or a message about Execute Queries | The tenant setting *Dataset Execute Queries REST API* is off. An admin has to enable it. |
| "Cannot find table 'TestData'" | The name in the DAX does not match the Fields pane. Renaming the query in Power Query does not always rename the table. |
| File is empty, or zero rows | The query returned nothing — usually the dataset has no data or did not refresh. |
| Flow succeeds but the file is 0 bytes | The **File content** field got the wrong dynamic content. It must be the query action's Body, not its status. |

## After the test passes

The real version is the same flow with more queries: one per page, or a single
wide query that returns everything the pages need. The HTML change is to replace
the workbook loader with `fetch('dashboard.json')` and an adapter that maps the
snapshot onto the shapes the charts already use. The design work does not
change.

The open question is hosting: the page needs the JSON without a login prompt.
That is easy if the page and the file live on the same SharePoint site, and
awkward anywhere else. Settle that before building the full version — see
[HTML-FROM-POWERBI.md](HTML-FROM-POWERBI.md).
