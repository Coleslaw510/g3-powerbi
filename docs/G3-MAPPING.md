# From the HTML dashboard to Power BI

A page-by-page and feature-by-feature map of `g3-dashboard` onto this project,
including the places where Power BI does things differently.

## Pages

| HTML | Power BI page | Notes |
| --- | --- | --- |
| `home` | Home | KPI strip, execution by account, funding against execution, account table |
| `sof` (Status of Funds) | Status of Funds | Adds a spend-against-plan line by fiscal month |
| `spend` (Spend Plans) | Spend Plans | Plan, plan to date, actual to date, variance |
| `ulo` (Unliquidated) | Unliquidated | Age buckets, open amount by account, open document list |
| `idt`, `at`, `sch`, `mob` | IDT, AT, Schools, Mob | One template, four pages, each with a page-level `Account[Program]` filter |

The HTML router used eight hash routes; Power BI uses the page navigator in the
left rail, which is generated from the page order.

## Features

| HTML | Power BI equivalent |
| --- | --- |
| File upload, parsed in the browser | `SourceFolder` parameter; Power Query reads the folder on refresh |
| Header-row detection in `loaders.js` | `fnHeaderRow` and `fnSheetKind` in the model, same logic |
| TDP / AFP / Allotment switch | Disconnected `View` table plus the `Level` measure |
| `G3.COLORS` series palette | Theme `dataColors`, in the same order |
| CSS design tokens in `base.css` | `tools/theme.py`, same hex values |
| Variance chips (5% / 10%) | `Pace Status` measure and the theme's good / neutral / bad colours |
| Aging buckets 0-30 … 180+ | `Age Bucket` calculated column, sorted by `Age Sort` |
| Pace against fiscal year elapsed | `FY Elapsed %` and `Pace Status` |
| Drill-down tables | `tableEx` visuals, same columns |
| "Data as of" line | `As Of Label` measure in the header card |

## Where Power BI differs

**Refresh is a schedule, not a button.** The HTML dashboard rebuilt when you
uploaded files. Here the model refreshes on a schedule set in the workspace, so
"current" means the last refresh. `As Of Label` uses `TODAY()`, which is the
refresh date.

**Conditional formatting is per visual.** The theme supplies good / neutral /
bad, but colouring a table's variance column still needs one Conditional
formatting rule on that column. The HTML dashboard did it automatically because
it was drawing the cells itself.

**Aging recalculates on refresh.** `Days Open` is a calculated column using
`TODAY()`. Calculated columns do not recalculate on open, only on refresh, so
aging is accurate as of the last refresh. If you need aging to move daily
without a refresh, convert `Days Open` to a measure — at the cost of not being
able to filter or bucket on it directly.

**Two tables, one name each.** `Account` is the dimension (one row per account,
carrying fund and program). `Accounts` is the Functional Area bridge that
spending rows join through. The HTML code kept these separate too, but Power BI
makes the distinction visible in the field list.

**No `build.py`.** The report is generated once and then refreshed in place. The
generator here is for changing the *design*, not for producing each day's
numbers.

## What did not carry over

- The in-browser XLSX parsing and the upload screen: the folder parameter
  replaces both.
- The custom drill-down interactions that opened a modal: Power BI's own
  drill-through and the visual header's "Focus mode" cover the same need.
- The print stylesheet.
