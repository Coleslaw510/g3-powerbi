# Data guide

## One folder in

Everything the model needs comes from a single folder, held in the
`SourceFolder` parameter. Default: `C:/G3/Source`.

To change it: **Transform data → Manage parameters → SourceFolder**, or edit
`G3 Dashboard.SemanticModel/definition/expressions.tmdl` and rebuild.

The five reports, straight out of GFEBS and the master key:

| Report | Feeds |
| --- | --- |
| G3 Master Key | Accounts, DPC, Commitment items, Units, Funding (TDP/AFP/Allotment), Spend plan keys |
| Status of Funds export | Execution: commitments, obligations, disbursements |
| Checkbook Drill Down - Commitments | Commitment and obligation entries by DPC |
| FMZ3 Unliquidated | Open commitments, aged |
| G3 Spend Plan | Monthly plan by account and prioritization |

## Files are recognised by content, not name

Nothing depends on a file or sheet name. For every workbook in the folder, every
worksheet is scanned: the first 20 rows are searched for the header row (the
first row that is all text with at least three labels), then the header labels
decide which report the sheet is.

| Sheet kind | Recognised by |
| --- | --- |
| Status of Funds | `contract_doc_no`, or `commitment_amt_cum` / `disbursement_amt_cum` |
| FMZ3 Unliquidated | `Earmarked Funds` plus `Amount Open (TC)` |
| Checkbook | `Entry Type`, `Amount`, and `Internal Order` or `DPC` |
| Spend plan | `Prioritization` plus at least six month columns |
| Master key tabs | `TDP`/`AFP` with `Account`; `UIC` with `Unit Name`; `TDC`; `Commitment Item` + `Description`; `Functional Area` + `Account` |

Column names are matched by alias, so `Total Expenditure`, `commitment_amt_cum`
and `Commitments Cum` all resolve to the commitment column. A column that is
genuinely absent becomes blank rather than breaking the refresh.

If two files contain the same report, the most recently modified one wins.

## Sign conventions

The Status of Funds export stores commitments and disbursements as negatives.
The model flips them so every number reads positive. `Obligation` is derived as
*total expenditure minus disbursement*. `ALLOBJ` appropriation lines are
dropped.

## The DPC join

FMZ3 carries the Internal Order on the *Earmarked Funds* document. The Status of
Funds export carries the same document number but no order, so the model joins
them and, when one document spans several orders, splits the amounts by each
order's share of `Amount Total`. That is what puts DPC on the program pages.

`NGDFHDOU` is excluded everywhere, matching the HTML dashboard.

## SharePoint or OneDrive instead of a local folder

Replace `Folder.Files(SourceFolder)` in the `fnRawSheets` expression with the
SharePoint connector:

```m
SharePoint.Files("https://yourtenant.sharepoint.com/sites/YourSite", [ApiVersion = 15])
```

Everything downstream keeps working — the rest of the query only needs the
`Name`, `Date modified` and `Content` columns. In the Power BI service you will
need to configure credentials for the data source once, in **Settings → Data
source credentials**.

## Refresh

In the Fabric or Power BI service, set a scheduled refresh on the semantic model
(up to eight times a day on Pro, more on Premium). There is no build step and no
report to republish: the model re-reads the folder and the report follows.

If the refresh gets slow as history accumulates, the usual fix is to move the
finished exports into a folder per fiscal year and filter on `FY`, rather than
letting one folder grow indefinitely.

## Customising

The account-to-fund and account-to-program mappings live in the `fnFundMap` and
`fnProgramMap` expressions in
`G3 Dashboard.SemanticModel/definition/expressions.tmdl`, generated from
`tools/m_code.py`. Edit both together — the generator is the source of truth.

Excluded DPCs are in `fnExcludedDPC`, same file.
