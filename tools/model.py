"""Semantic model specification for the G3 Dashboard.

Plain Python data that `emit_tmdl` turns into TMDL files. Keeping the model as
data means the report pages, the docs and the validation script all read the
same field names.
"""

CURRENCY = "$#,0"
CURRENCY2 = "$#,0.00"
PERCENT = "0.0%"
INT = "#,##0"
DATE = "Short Date"

# --------------------------------------------------------------------------
# Tables
# --------------------------------------------------------------------------
# partition: ("m", query_name) or ("calculated", dax)

TABLES = []


def table(name, description, columns, measures=None, partition=None, hidden=False):
    TABLES.append(
        {
            "name": name,
            "description": description,
            "columns": columns,
            "measures": measures or [],
            "partition": partition,
            "hidden": hidden,
        }
    )


def col(name, data_type, source=None, fmt=None, hidden=False, summarize="none", sort_by=None, description=None, expression=None):
    return {
        "name": name,
        "dataType": data_type,
        "sourceColumn": source if source is not None else name,
        "formatString": fmt,
        "isHidden": hidden,
        "summarizeBy": summarize,
        "sortByColumn": sort_by,
        "description": description,
        "expression": expression,
    }


def measure(name, dax, fmt=None, description=None, folder=None):
    return {"name": name, "expression": dax, "formatString": fmt, "description": description, "displayFolder": folder}


# ---- FY ------------------------------------------------------------------
table(
    "FY",
    "One row per fiscal year found in the data. October starts a new fiscal year.",
    [
        col("FY", "string", description="Fiscal year, four characters, e.g. 2027."),
        col("FY Label", "string", description="Display label, e.g. FY2027."),
        col("FY Start Date", "dateTime", fmt=DATE),
        col("FY End Date", "dateTime", fmt=DATE),
    ],
    measures=[
        measure("FY Name", "MAX ( 'FY'[FY Label] )", None, "The fiscal year in context."),
    ],
    partition=("m", "FY"),
)

# ---- Month ---------------------------------------------------------------
table(
    "Fiscal Month",
    "Fiscal month: 1 = October, 12 = September.",
    [
        col("FM", "int64", fmt="0", description="Fiscal month number, 1 = October."),
        col("Month", "string", sort_by="FM"),
        col("Month Short", "string", sort_by="FM"),
    ],
    partition=("m", "Month"),  # M query key stays "Month"
)

# ---- Fund ----------------------------------------------------------------
table(
    "Fund",
    "The three OMNG funds this dashboard tracks.",
    [
        col("Fund", "string"),
        col("Fund Name", "string"),
        col("Sort", "int64", hidden=True, fmt="0"),
    ],
    partition=("m", "Fund"),
)

# ---- View (disconnected switch) ------------------------------------------
table(
    "View",
    "Disconnected table that drives the TDP / AFP / Allotment switch. Nothing joins to it.",
    [
        col("View", "string", description="TDP, AFP or Allotment."),
        col("View Help", "string"),
        col("Sort", "int64", hidden=True, fmt="0"),
    ],
    measures=[
        measure("View Label", 'SELECTEDVALUE ( \'View\'[View], "TDP" )', None, "The funding view in context."),
    ],
    partition=("m", "View"),
)

# ---- Account -------------------------------------------------------------
table(
    "Account",
    "One row per account. Carries the fund and the program page it feeds.",
    [
        col("Account", "string", description="Account name, e.g. IDT, AT, SCHOOLS."),
        col("Account Key", "string", hidden=True),
        col("Fund", "string", description="206010, 206011, 206510 or Unmapped."),
        col("Program", "string", description="IDT, AT, Schools, Mob or blank."),
    ],
    measures=[
        measure("Account Count", "COUNTROWS ( Account )", INT, "Number of accounts in context."),
    ],
    partition=("m", "Account"),
)

# ---- Accounts (Functional Area bridge) -----------------------------------
table(
    "Accounts",
    "Functional Area to Account. Every spending row joins here to find its account.",
    [
        col("Functional Area", "string", description="Functional Area as it appears in the export."),
        col("FA Key", "string", hidden=True, description="Normalised join key."),
        col("Account", "string"),
        col("Account Key", "string", hidden=True),
        col("Pay Group", "string", description="First five digits of the Functional Area, when they are digits."),
    ],
    partition=("m", "Accounts"),
)

# ---- DPC -----------------------------------------------------------------
table(
    "DPC",
    "DPC (Internal Order) key: the detail project code and its TDC.",
    [
        col("DPC", "string", description="Internal Order / DPC code."),
        col("DPC Key", "string", hidden=True),
        col("DPC Name", "string", description="Description from the master key."),
        col("Account", "string"),
        col("TDC Name", "string", description="TDC grouping, e.g. UNIT TRAINING."),
    ],
    partition=("m", "DPC"),
)

# ---- CommitmentItem ------------------------------------------------------
table(
    "CommitmentItem",
    "Commitment item (FIPEX) key.",
    [
        col("Commitment Item", "string"),
        col("Description", "string"),
    ],
    partition=("m", "CommitmentItem"),
)

# ---- Units ---------------------------------------------------------------
table(
    "Units",
    "Unit hierarchy: MSC, then Battalion / Unit, then UIC.",
    [
        col("UIC", "string", description="Unit Identification Code as it appears in the export."),
        col("UIC Key", "string", hidden=True),
        col("Unit Name", "string"),
        col("Level Name", "string", description="MSC, Battalion / Unit or UIC."),
        col("MSC Key", "string", hidden=True),
        col("MSC Name", "string"),
        col("Battalion Key", "string", hidden=True),
        col("Battalion Name", "string"),
        col("Parent Key", "string", hidden=True),
    ],
    partition=("m", "Units"),
    hidden=False,
)

# ---- Funding -------------------------------------------------------------
table(
    "Funding",
    "TDP, AFP and Allotment per account per fiscal year.",
    [
        col("Account", "string"),
        col("Account Key", "string", hidden=True),
        col("Fiscal Year", "string"),
        col("TDP", "double", fmt=CURRENCY2, summarize="sum", description="Total Distributed Plan, full year."),
        col("AFP", "double", fmt=CURRENCY2, summarize="sum", description="Authority to Fund the Program."),
        col("Allotment", "double", fmt=CURRENCY2, summarize="sum", description="Funding available now."),
        col("SAG", "string"),
        col("MDEP", "string"),
    ],
    partition=("m", "Funding"),
)

# ---- SOF -----------------------------------------------------------------
table(
    "SOF",
    "Status of Funds export: the execution lines, one row per document and DPC.",
    [
        col("Document", "string", description="contract_doc_no."),
        col("Document Key", "string", hidden=True),
        col("Commitment Item", "string"),
        col("Functional Area", "string"),
        col("FA Key", "string", hidden=True),
        col("Account", "string", hidden=True, description="Denormalised for debugging; filter Account instead."),
        col("Appropriation", "string"),
        col("Fund Raw", "string", description="fund_fonds as exported, e.g. 206010D27."),
        col("FY", "string"),
        col("FM", "int64", fmt="0"),
        col("Commitment", "double", fmt=CURRENCY2, summarize="sum", description="Total expenditure, sign flipped."),
        col("Disbursement", "double", fmt=CURRENCY2, summarize="sum", description="Disbursed, sign flipped."),
        col("Obligation", "double", fmt=CURRENCY2, summarize="sum", description="Total expenditure minus disbursement."),
        col("UIC", "string"),
        col("UIC Key", "string", hidden=True),
        col("DPC", "string", description="Order from FMZ3 Earmarked Funds, split when a document carries several."),
    ],
    measures=[
        measure("Documents", "DISTINCTCOUNT ( SOF[Document] )", INT, "Documents in the export.", "Volume"),
    ],
    partition=("m", "SOF"),
)

# ---- Commitments ---------------------------------------------------------
table(
    "Commitment Log",
    "Checkbook drill down. Commitment rows count toward execution; Obligation rows are for DPC tracking only.",
    [
        col("Type", "string", description="Commitment or Obligation."),
        col("Entry Type", "string"),
        col("DPC", "string"),
        col("DPC Key", "string", hidden=True),
        col("Account", "string"),
        col("Amount", "double", source="Amount Signed", fmt=CURRENCY2, summarize="sum", description="Sign corrected so each entry type reads positive."),
        col("SDN", "string"),
        col("Fund Raw", "string"),
        col("Pay Group", "string"),
        col("UIC", "string"),
        col("UIC Key", "string", hidden=True),
        col("Journal Date", "string"),
    ],
    partition=("m", "Commitments"),
)

# ---- FMZ3 ----------------------------------------------------------------
table(
    "FMZ3",
    "Unliquidated report: open commitments, aged from the posting date.",
    [
        col("Earmarked Funds", "string", description="Earmarked Funds document; joins to SOF contract_doc_no."),
        col("Document Key", "string", hidden=True),
        col("Amount Open", "double", fmt=CURRENCY2, summarize="sum"),
        col("Amount Total", "double", fmt=CURRENCY2, summarize="sum"),
        col("Posting Date", "dateTime", fmt=DATE),
        col("Document Date", "dateTime", fmt=DATE),
        col("Order", "string"),
        col("Order Key", "string", hidden=True),
        col("Commitment Item", "string"),
        col("Functional Area", "string"),
        col("FA Key", "string", hidden=True),
        col("Account", "string"),
        col("Header Text", "string"),
        col("Document Type", "string"),
        col("Supplier", "string"),
        col("Days Open", "int64", fmt="0", expression="DATEDIFF ( FMZ3[Posting Date], TODAY (), DAY )"),
        col(
            "Age Bucket",
            "string",
            sort_by="Age Sort",
            expression=(
                "VAR d = FMZ3[Days Open]\n"
                "RETURN\n"
                "    SWITCH ( TRUE (),\n"
                '        ISBLANK ( d ), "Unknown",\n'
                '        d <= 30, "0-30 days",\n'
                '        d <= 60, "31-60 days",\n'
                '        d <= 90, "61-90 days",\n'
                '        d <= 180, "91-180 days",\n'
                '        "180+ days"\n'
                "    )"
            ),
        ),
        col(
            "Age Sort",
            "int64",
            fmt="0",
            hidden=True,
            expression=(
                "VAR d = FMZ3[Days Open]\n"
                "RETURN\n"
                "    SWITCH ( TRUE (), ISBLANK ( d ), 9, d <= 30, 1, d <= 60, 2, d <= 90, 3, d <= 180, 4, 5 )"
            ),
        ),
    ],
    partition=("m", "FMZ3"),
)

# ---- SpendPlan -----------------------------------------------------------
table(
    "SpendPlan",
    "Spend plan, unpivoted: one row per account, prioritization and fiscal month.",
    [
        col("Account", "string"),
        col("Prioritization", "string"),
        col("Fiscal Year", "string"),
        col("FM", "int64", fmt="0"),
        col("Value", "double", fmt=CURRENCY2, summarize="sum", description="Planned amount for that month."),
    ],
    partition=("m", "SpendPlan"),
)

# ---- SpendPlanKey --------------------------------------------------------
table(
    "SpendPlanKey",
    "Prioritization to Account, from the Spend Plan tab of the master key.",
    [
        col("Prioritization", "string"),
        col("Prioritization Key", "string", hidden=True),
        col("Account", "string"),
    ],
    partition=("m", "SpendPlanKey"),
    hidden=True,
)

# ---- Measures ------------------------------------------------------------
# A dedicated table keeps the field list readable. Every measure lives here.
MEASURES = [
    # Funding levels
    measure("TDP", "SUM ( Funding[TDP] )", CURRENCY, "Total Distributed Plan, full year.", "Funding"),
    measure("AFP", "SUM ( Funding[AFP] )", CURRENCY, "Authority to Fund the Program, through a date.", "Funding"),
    measure("Allotment", "SUM ( Funding[Allotment] )", CURRENCY, "Funding available now.", "Funding"),
    measure(
        "Level",
        'SWITCH ( [View Label], "AFP", [AFP], "Allotment", [Allotment], [TDP] )',
        CURRENCY,
        "The funding level for the selected view: TDP, AFP or Allotment.",
        "Funding",
    ),
    # Execution
    measure(
        "Commitments",
        'CALCULATE ( SUM ( Commitments[Amount] ), Commitments[Type] = "Commitment" )',
        CURRENCY,
        "Upcoming commitments. Counted against TDP only.",
        "Execution",
    ),
    measure("Obligations", "SUM ( SOF[Obligation] )", CURRENCY, "Obligations from the Status of Funds export.", "Execution"),
    measure("Disbursements", "SUM ( SOF[Disbursement] )", CURRENCY, "Disbursements from the Status of Funds export.", "Execution"),
    measure("Spend", "[Obligations] + [Disbursements]", CURRENCY, "Obligations plus disbursements. Used for spend plans and program pages.", "Execution"),
    measure(
        "Execution",
        'IF ( [View Label] = "TDP", [Commitments] + [Spend], [Spend] )',
        CURRENCY,
        "What has been executed under the selected view.",
        "Execution",
    ),
    measure("Balance", "[Level] - [Execution]", CURRENCY, "Funding level minus execution.", "Execution"),
    measure("% Executed", "DIVIDE ( [Execution], [Level] )", PERCENT, "Execution as a share of the funding level.", "Execution"),
    # Pace
    measure("As Of Date", "TODAY ()", DATE, "The reporting date used for aging and pace.", "Pace"),
    measure(
        "FY Elapsed %",
        "VAR s = MIN ( 'FY'[FY Start Date] )\n"
        "VAR e = MAX ( 'FY'[FY End Date] )\n"
        "VAR total = e - s + 1\n"
        "VAR elapsed = MIN ( MAX ( [As Of Date] - s + 1, 0 ), total )\n"
        "RETURN\n"
        "    DIVIDE ( elapsed, total )",
        PERCENT,
        "How far through the fiscal year we are.",
        "Pace",
    ),
    measure(
        "Pace Status",
        "VAR used = DIVIDE ( [Spend], [Level] )\n"
        "VAR expected = [FY Elapsed %]\n"
        "RETURN\n"
        "    SWITCH ( TRUE (),\n"
        "        ISBLANK ( used ) || ISBLANK ( expected ) || [Level] = 0, \"n/a\",\n"
        "        ABS ( used - expected ) <= 0.05, \"On pace\",\n"
        "        used > expected, \"Over pace\",\n"
        "        \"Under pace\"\n"
        "    )",
        None,
        "Compares spend against time elapsed. Commitments are excluded because they can be months out.",
        "Pace",
    ),
    # Spend plan
    measure("Planned", "SUM ( SpendPlan[Value] )", CURRENCY, "Full-year planned amount.", "Spend plan"),
    measure(
        "Current FM",
        "CALCULATE ( MAX ( SOF[FM] ), REMOVEFILTERS ( 'Fiscal Month' ) )",
        "0",
        "The latest fiscal month that has actuals.",
        "Spend plan",
    ),
    measure(
        "Planned To Date",
        "VAR cur = [Current FM]\nRETURN\n    CALCULATE ( [Planned], 'Fiscal Month'[FM] <= cur )",
        CURRENCY,
        "Plan through the latest month with actuals.",
        "Spend plan",
    ),
    measure("Actual To Date", "[Spend]", CURRENCY, "Obligations plus disbursements to date.", "Spend plan"),
    measure(
        "Variance To Date",
        "VAR p = [Planned To Date]\nRETURN\n    DIVIDE ( [Actual To Date] - p, p )",
        PERCENT,
        "Actual against plan to date. Positive means over plan.",
        "Spend plan",
    ),
    measure(
        "Accounts Off Plan",
        "COUNTROWS ( FILTER ( VALUES ( Account[Account] ), ABS ( [Variance To Date] ) > 0.05 ) )",
        INT,
        "Accounts more than 5 percent away from plan to date.",
        "Spend plan",
    ),
    # Unliquidated
    measure("Open Amount", "SUM ( FMZ3[Amount Open] )", CURRENCY, "Open unliquidated amount.", "Unliquidated"),
    measure("Open Documents", "COUNTROWS ( FMZ3 )", INT, "Open documents.", "Unliquidated"),
    measure("Over 90 Days", "CALCULATE ( [Open Amount], FMZ3[Days Open] > 90 )", CURRENCY, "Open more than 90 days.", "Unliquidated"),
    measure("Over 180 Days", "CALCULATE ( [Open Amount], FMZ3[Days Open] > 180 )", CURRENCY, "Open more than 180 days.", "Unliquidated"),
    measure(
        "Oldest Document Days",
        "MAX ( FMZ3[Days Open] )",
        "0",
        "Days open on the oldest open document.",
        "Unliquidated",
    ),
    # Labels
    measure(
        "As Of Label",
        '"Data as of " & FORMAT ( [As Of Date], "dd mmm yyyy" )',
        None,
        "Caption for the report header.",
        "Labels",
    ),
]

TABLES.append(
    {
        "name": "_Measures",
        "description": "Home for every measure, so the field list stays readable.",
        "columns": [col("Placeholder", "string", hidden=True)],
        "measures": MEASURES,
        "partition": ("m", "_Measures"),
        "hidden": False,
    }
)

# --------------------------------------------------------------------------
# Relationships: (from table, from column, to table, to column)
# --------------------------------------------------------------------------
RELATIONSHIPS = [
    ("Funding", "Fiscal Year", "FY", "FY"),
    ("SOF", "FY", "FY", "FY"),
    ("SpendPlan", "Fiscal Year", "FY", "FY"),
    ("SOF", "FM", "Fiscal Month", "FM"),
    ("SpendPlan", "FM", "Fiscal Month", "FM"),
    ("Account", "Fund", "Fund", "Fund"),
    ("Accounts", "Account", "Account", "Account"),
    ("Funding", "Account", "Account", "Account"),
    ("Commitment Log", "Account", "Account", "Account"),
    ("FMZ3", "Account", "Account", "Account"),
    ("SpendPlan", "Account", "Account", "Account"),
    ("SOF", "FA Key", "Accounts", "FA Key"),
    ("SOF", "DPC", "DPC", "DPC"),
    ("Commitment Log", "DPC", "DPC", "DPC"),
    ("SOF", "Commitment Item", "CommitmentItem", "Commitment Item"),
    ("FMZ3", "Commitment Item", "CommitmentItem", "Commitment Item"),
    ("SOF", "UIC", "Units", "UIC"),
    ("SpendPlan", "Prioritization", "SpendPlanKey", "Prioritization"),
]

# Columns that exist only to carry a relationship or a sort; hidden in the
# field list but still usable.
RELATIONSHIP_ONLY = {
    ("Account", "Fund"),
    ("Accounts", "Account"),
    ("SOF", "FA Key"),
    ("SOF", "DPC"),
    ("Commitments", "DPC"),
    ("SOF", "Commitment Item"),
    ("FMZ3", "Commitment Item"),
    ("SOF", "UIC"),
    ("SpendPlan", "Prioritization"),
    ("SpendPlan", "Account"),
    ("Funding", "Account"),
}
