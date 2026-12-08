"""Emit the PBIR report definition for the G3 Dashboard.

Layout follows the HTML dashboard: a fixed left rail of page links, a title
block, a filter strip, then a grid of KPI cards and charts on a 1280 x 720
canvas. Everything is generated from the small builder API below so the eight
pages stay visually consistent.
"""

import json
import os
import shutil
import uuid

import theme

SCHEMA_BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VERSION_META = "1.0.0"
REPORT_VER = "3.3.0"
PAGES_VER = "1.1.0"
PAGE_VER = "2.1.0"
VISUAL_VER = "2.13.0"

PAGE_W, PAGE_H = 1280, 720
RAIL = 168
PAD = 16
X0 = RAIL + PAD
CW = PAGE_W - X0 - PAD
GAP = 12

T = theme.TOKENS
NS = uuid.UUID("9d2f4c11-7a3e-4b58-8e21-5c6b0f3a91d4")


def fid(*parts):
    return uuid.uuid5(NS, "|".join(parts)).hex[:20]


# --------------------------------------------------------------------------
# Field references and formatting literals
# --------------------------------------------------------------------------
def lit(value):
    if isinstance(value, bool):
        s = "true" if value else "false"
    elif isinstance(value, (int, float)):
        s = f"{value}D"
    else:
        s = "'" + str(value).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def _field(kind, table, prop):
    return {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": prop}}


def col_ref(table, prop):
    return _field("Column", table, prop)


def measure_ref(table, prop):
    return _field("Measure", table, prop)


def _proj(field, table, prop, active=False):
    d = {"field": field, "queryRef": f"{table}.{prop}", "nativeQueryRef": prop}
    if active:
        d["active"] = True
    return d


def cproj(table, prop, active=False):
    return _proj(col_ref(table, prop), table, prop, active)


def mproj(prop, table="_Measures"):
    return _proj(measure_ref(table, prop), table, prop)


def objs(**kwargs):
    """Build a visual `objects` block: objs(labels=dict(show=False))."""
    out = {}
    for name, props in kwargs.items():
        out[name] = [{"properties": {k: lit(v) for k, v in props.items()}}]
    return out


COLOR_KEYS = ("color", "fontColor", "backColor", "gridlineColor")


def container(**kwargs):
    """Build a `visualContainerObjects` block.

    Each keyword is an object name. The value is either a colour string, which
    becomes the object's `color`, or a dict of property names to values.
    """
    out = {}
    for name, spec in kwargs.items():
        if isinstance(spec, str):
            props = {"show": lit(True), "color": {"solid": {"color": lit(spec)}}}
        else:
            props = {}
            for k, v in spec.items():
                if k in COLOR_KEYS and isinstance(v, str):
                    props[k] = {"solid": {"color": lit(v)}}
                else:
                    props[k] = lit(v)
        out[name] = [{"properties": props}]
    return out


def title(text, show=True):
    return {"title": [{"properties": {"show": lit(show), "text": lit(text)}}]}


def panel(title_text=None, shadow=True):
    """Standard card chrome: white fill, hairline border, soft shadow."""
    co = container(
        background=T["panel"],
        border=T["line"],
    )
    co["border"][0]["properties"]["radius"] = lit(12)
    co["dropShadow"] = [{"properties": {"show": lit(shadow), "preset": lit("BottomRight")}}]
    co["visualHeader"] = [{"properties": {"show": lit(False)}}]
    if title_text == "":
        co["title"] = [{"properties": {"show": lit(False)}}]
    elif title_text is not None:
        co["title"] = [
            {
                "properties": {
                    "show": lit(True),
                    "text": lit(title_text),
                    "fontColor": {"solid": {"color": lit(T["text"])}},
                    "fontSize": lit(11),
                    "alignment": lit("left"),
                }
            }
        ]
    return co


# --------------------------------------------------------------------------
# Visual builders
# --------------------------------------------------------------------------
class Page:
    def __init__(self, slug, display_name, filters=None):
        self.slug = slug
        self.display_name = display_name
        self.filters = filters or []
        self.visuals = []
        self._z = 0

    def _next(self):
        self._z += 1
        return self._z

    def add(self, visual_type, name, x, y, w, h, query=None, objects=None, container_objects=None, sort=None):
        v = {
            "$schema": f"{SCHEMA_BASE}/visualContainer/{VISUAL_VER}/schema.json",
            "name": name,
            "position": {
                "x": round(x),
                "y": round(y),
                "z": self._next() * 100,
                "height": round(h),
                "width": round(w),
                "tabOrder": self._next(),
            },
            "visual": {"visualType": visual_type, "drillFilterOtherVisuals": True},
        }
        if query:
            v["visual"]["query"] = query
        if objects:
            v["visual"]["objects"] = objects
        if container_objects:
            v["visual"]["visualContainerObjects"] = container_objects
        if sort:
            v["visual"]["query"] = v["visual"].get("query", {})
            v["visual"]["query"]["sortDefinition"] = {"sort": [sort]}
        self.visuals.append(v)
        return v

    # ---- pieces -----------------------------------------------------
    def text(self, name, x, y, w, h, value, size=10, color=None, bold=False, align=None, bg=None):
        run = {"value": value}
        style = {"fontFamily": "Segoe UI Semibold" if bold else "Segoe UI", "fontSize": f"{size}pt"}
        if color:
            style["color"] = color
        run["textStyle"] = style
        para = {"textRuns": [run]}
        if align:
            para["horizontalTextAlignment"] = align
        return self.add(
            "textbox",
            name,
            x,
            y,
            w,
            h,
            objects={"general": [{"properties": {"paragraphs": [para]}}]},
            container_objects=container(background=bg or T["bg"]),
        )

    def card(self, name, x, y, w, h, measure, label=None, size=22, color=None):
        return self.add(
            "card",
            name,
            x,
            y,
            w,
            h,
            query={"queryState": {"Values": {"projections": [mproj(measure)]}}},
            objects=objs(
                labels={
                    "fontSize": size,
                    "bold": True,
                    "color": color or T["text"],
                    "fontFamily": "Segoe UI Semibold",
                },
                categoryLabels={"show": False, "fontSize": 9, "color": T["muted"]},
            ),
            container_objects=panel(label if label is not None else measure),
        )

    def chart(
        self,
        kind,
        name,
        x,
        y,
        w,
        h,
        title_text,
        category=None,
        series=None,
        values=(),
        stacked=False,
        sort_desc=False,
        legend=True,
        labels=False,
    ):
        state = {}
        if category:
            state["Category"] = {"projections": [cproj(*category)]}
        if series:
            state["Series"] = {"projections": [cproj(*series)]}
        state["Y"] = {"projections": [mproj(v) for v in values]}

        o = objs(
            legend={"show": legend, "position": "Top", "fontSize": 9, "fontColor": T["muted"]},
            labels={"show": labels, "fontSize": 9, "color": T["text"]},
            categoryAxis={
                "show": True,
                "fontSize": 9,
                "fontColor": T["muted"],
                "showAxisTitle": False,
                "gridlineShow": False,
            },
            valueAxis={
                "show": True,
                "fontSize": 9,
                "fontColor": T["soft"],
                "gridlineColor": T["line2"],
                "showAxisTitle": False,
                "labelDisplayUnits": 0,
            },
        )
        if stacked:
            o["stacking"] = [{"properties": {"stacking": lit("Stacked")}}]

        sort = None
        if sort_desc and values:
            sort = {"field": measure_ref("_Measures", values[0]), "direction": "Descending"}

        return self.add(
            kind,
            name,
            x,
            y,
            w,
            h,
            query={"queryState": state},
            objects=o,
            container_objects=panel(title_text),
            sort=sort,
        )

    def table(self, name, x, y, w, h, title_text, columns):
        projs = []
        for item in columns:
            if len(item) == 3 and item[2] == "measure":
                projs.append(mproj(item[1], item[0]))
            else:
                projs.append(cproj(item[0], item[1]))
        return self.add(
            "tableEx",
            name,
            x,
            y,
            w,
            h,
            query={"queryState": {"Values": {"projections": projs}}},
            objects=objs(
                grid={
                    "gridVertical": False,
                    "gridHorizontal": True,
                    "gridHorizontalColor": T["line2"],
                    "rowPadding": 6,
                },
                columnHeaders={"fontColor": T["muted"], "backColor": T["panel2"], "fontSize": 9, "bold": True},
                values={"fontColor": T["text"], "fontSize": 9},
            ),
            container_objects=panel(title_text),
        )

    def slicer(self, name, x, y, w, h, table, column, title_text, single=False):
        o = objs(
            header={"show": True, "fontColor": T["muted"], "textSize": 9},
            items={"fontColor": T["text"], "textSize": 9},
            data={"mode": "Dropdown"},
        )
        if single:
            o["selection"] = [{"properties": {"singleSelect": lit(True)}}]
        return self.add(
            "slicer",
            name,
            x,
            y,
            w,
            h,
            query={"queryState": {"Values": {"projections": [cproj(table, column, active=True)]}}},
            objects=o,
            container_objects=panel(title_text),
        )

    # ---- shell ------------------------------------------------------
    def chrome(self):
        """Left rail, brand block, page navigator and page title."""
        rail = container(background=T["panel"], border=T["line"])
        rail["border"][0]["properties"]["radius"] = lit(0)
        self.add("pageNavigator", "nav", 0, 56, RAIL, PAGE_H - 56, container_objects=rail)
        self.text("brand", 14, 8, RAIL - 28, 34, "G3", size=20, color=T["navy"], bold=True)
        self.text("brandsub", 14, 40, RAIL - 28, 14, "RESOURCE MGMT", size=7,
                  color=T["soft"], bold=True)
        self.text("pagetitle", X0, 14, CW - 300, 30, self.display_name, size=20,
                  color=T["text"], bold=True)

    def to_json(self):
        page = {
            "$schema": f"{SCHEMA_BASE}/page/{PAGE_VER}/schema.json",
            "name": self.slug,
            "displayName": self.display_name,
            "displayOption": "FitToPage",
            "height": PAGE_H,
            "width": PAGE_W,
            "objects": {
                "background": [
                    {
                        "properties": {
                            "color": {"solid": {"color": lit(T["bg"])}},
                            "transparency": lit(0),
                        }
                    }
                ]
            },
        }
        if self.filters:
            page["filterConfig"] = {"filters": self.filters}
        return page


# --------------------------------------------------------------------------
# Page-level filter helper
# --------------------------------------------------------------------------
def categorical_filter(entity, prop, value, alias="f"):
    return {
        "name": fid("filter", entity, prop, str(value)),
        "field": col_ref(entity, prop),
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": alias, "Entity": entity, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {
                                    "Column": {
                                        "Expression": {"SourceRef": {"Source": alias}},
                                        "Property": prop,
                                    }
                                }
                            ],
                            "Values": [[{"Literal": {"Value": "'" + str(value) + "'"}}]],
                        }
                    }
                }
            ],
        },
    }


# --------------------------------------------------------------------------
# Shared blocks
# --------------------------------------------------------------------------
def col(n, i, gap=GAP, total=CW, x0=X0):
    w = (total - gap * (n - 1)) / n
    return x0 + i * (w + gap), w


def subtitle(p, text_value, y=48):
    p.text("subtitle", X0, y, CW - 300, 18, text_value, size=9, color=T["muted"])


def view_slicer(p, x, y, w, h=52):
    p.slicer("sl_view", x, y, w, h, "View", "View", "Funding view", single=True)


def filter_row(p, items, y=76, h=52):
    """A strip of slicers spanning the content width: items are
    (name, table, column, label, single_select)."""
    for i, (name, table, column, label, single) in enumerate(items):
        x, w = col(len(items), i)
        p.slicer(name, x, y, w, h, table, column, label, single=single)


def kpi_row(p, y, items, h=92):
    for i, (name, measure, label, color) in enumerate(items):
        x, w = col(len(items), i)
        p.card(name, x, y, w, h, measure, label, color=color)


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_home():
    p = Page("home", "Home")
    p.chrome()
    subtitle(p, "Fiscal execution, spend plans and unliquidated commitments at a glance.")

    p.card("asof", X0 + CW - 260, 8, 260, 44, "As Of Label", "", size=11, color=T["muted"])

    filter_row(
        p,
        [
            ("sl_view", "View", "View", "Funding view", True),
            ("sl_fund", "Fund", "Fund", "Fund", False),
            ("sl_fy", "FY", "FY Label", "Fiscal year", False),
            ("sl_acct", "Account", "Account", "Account", False),
        ],
    )

    kpi_row(
        p,
        140,
        [
            ("k1", "Level", "Funding level", T["navy"]),
            ("k2", "Execution", "Execution", T["text"]),
            ("k3", "% Executed", "Percent executed", T["accent"]),
            ("k4", "Balance", "Balance", T["good"]),
        ],
    )

    p.chart(
        "barChart",
        "c1",
        X0,
        248,
        (CW - GAP) / 2,
        232,
        "Execution by account",
        category=("Account", "Account"),
        values=("Commitments", "Obligations", "Disbursements"),
        stacked=True,
        sort_desc=True,
    )
    p.chart(
        "columnChart",
        "c2",
        X0 + (CW - GAP) / 2 + GAP,
        248,
        (CW - GAP) / 2,
        232,
        "Funding level against execution",
        category=("Account", "Account"),
        values=("Level", "Execution"),
        legend=True,
    )
    p.table(
        "t1",
        X0,
        492,
        CW,
        212,
        "Accounts",
        [
            ("Account", "Account"),
            ("_Measures", "Level", "measure"),
            ("_Measures", "Commitments", "measure"),
            ("_Measures", "Obligations", "measure"),
            ("_Measures", "Disbursements", "measure"),
            ("_Measures", "Execution", "measure"),
            ("_Measures", "Balance", "measure"),
            ("_Measures", "% Executed", "measure"),
            ("_Measures", "Pace Status", "measure"),
        ],
    )
    return p


def page_sof():
    p = Page("sof", "Status of Funds")
    p.chrome()
    subtitle(p, "Execution against TDP, AFP or Allotment, by account and by month.")

    filter_row(
        p,
        [
            ("sl_view", "View", "View", "Funding view", True),
            ("sl_fund", "Fund", "Fund", "Fund", False),
            ("sl_fy", "FY", "FY Label", "Fiscal year", False),
            ("sl_month", "Fiscal Month", "Month Short", "Month", False),
        ],
    )

    kpi_row(
        p,
        140,
        [
            ("k1", "Level", "Funding level", T["navy"]),
            ("k2", "Execution", "Execution", T["text"]),
            ("k3", "Balance", "Balance", T["good"]),
            ("k4", "% Executed", "Percent executed", T["accent"]),
            ("k5", "Pace Status", "Pace", T["warn"]),
        ],
    )

    p.chart(
        "barChart",
        "c1",
        X0,
        248,
        (CW - GAP) / 2,
        232,
        "Execution by account",
        category=("Account", "Account"),
        values=("Commitments", "Obligations", "Disbursements"),
        stacked=True,
        sort_desc=True,
    )
    p.chart(
        "lineChart",
        "c2",
        X0 + (CW - GAP) / 2 + GAP,
        248,
        (CW - GAP) / 2,
        232,
        "Spend against plan by fiscal month",
        category=("Fiscal Month", "Month Short"),
        values=("Spend", "Planned"),
    )
    p.table(
        "t1",
        X0,
        492,
        CW,
        212,
        "Execution detail",
        [
            ("Account", "Account"),
            ("_Measures", "Level", "measure"),
            ("_Measures", "Commitments", "measure"),
            ("_Measures", "Obligations", "measure"),
            ("_Measures", "Disbursements", "measure"),
            ("_Measures", "Execution", "measure"),
            ("_Measures", "Balance", "measure"),
            ("_Measures", "% Executed", "measure"),
            ("_Measures", "Pace Status", "measure"),
        ],
    )
    return p


def page_spend_plans():
    p = Page("spend-plans", "Spend Plans")
    p.chrome()
    subtitle(p, "Plan against actual, through the latest month with data.")

    filter_row(
        p,
        [
            ("sl_fund", "Fund", "Fund", "Fund", False),
            ("sl_fy", "FY", "FY Label", "Fiscal year", False),
            ("sl_acct", "Account", "Account", "Account", False),
        ],
    )

    kpi_row(
        p,
        140,
        [
            ("k1", "Planned", "Planned, full year", T["navy"]),
            ("k2", "Planned To Date", "Planned to date", T["soft"]),
            ("k3", "Actual To Date", "Actual to date", T["text"]),
            ("k4", "Variance To Date", "Variance to date", T["warn"]),
            ("k5", "Accounts Off Plan", "Accounts off plan", T["bad"]),
        ],
    )

    p.chart(
        "barChart",
        "c1",
        X0,
        248,
        (CW - GAP) / 2,
        232,
        "Planned against actual by account",
        category=("Account", "Account"),
        values=("Planned To Date", "Actual To Date"),
        sort_desc=True,
    )
    p.chart(
        "columnChart",
        "c2",
        X0 + (CW - GAP) / 2 + GAP,
        248,
        (CW - GAP) / 2,
        232,
        "Planned against actual by month",
        category=("Fiscal Month", "Month Short"),
        values=("Planned", "Spend"),
    )
    p.table(
        "t1",
        X0,
        492,
        CW,
        212,
        "Spend plan detail",
        [
            ("Account", "Account"),
            ("SpendPlanKey", "Prioritization"),
            ("_Measures", "Planned", "measure"),
            ("_Measures", "Planned To Date", "measure"),
            ("_Measures", "Actual To Date", "measure"),
            ("_Measures", "Variance To Date", "measure"),
        ],
    )
    return p


def page_unliquidated():
    p = Page("unliquidated", "Unliquidated")
    p.chrome()
    subtitle(p, "Open commitments aged from the posting date.")

    filter_row(
        p,
        [
            ("sl_fund", "Fund", "Fund", "Fund", False),
            ("sl_acct", "Account", "Account", "Account", False),
            ("sl_age", "FMZ3", "Age Bucket", "Age bucket", False),
        ],
    )

    kpi_row(
        p,
        140,
        [
            ("k1", "Open Amount", "Open amount", T["navy"]),
            ("k2", "Open Documents", "Open documents", T["text"]),
            ("k3", "Over 90 Days", "Over 90 days", T["warn"]),
            ("k4", "Over 180 Days", "Over 180 days", T["bad"]),
            ("k5", "Oldest Document Days", "Oldest, days", T["muted"]),
        ],
    )

    p.chart(
        "columnChart",
        "c1",
        X0,
        248,
        (CW - GAP) / 2,
        232,
        "Open amount by age",
        category=("FMZ3", "Age Bucket"),
        values=("Open Amount",),
    )
    p.chart(
        "barChart",
        "c2",
        X0 + (CW - GAP) / 2 + GAP,
        248,
        (CW - GAP) / 2,
        232,
        "Open amount by account",
        category=("Account", "Account"),
        values=("Open Amount",),
        sort_desc=True,
    )
    p.table(
        "t1",
        X0,
        492,
        CW,
        212,
        "Open documents",
        [
            ("FMZ3", "Earmarked Funds"),
            ("FMZ3", "Order"),
            ("Account", "Account"),
            ("FMZ3", "Posting Date"),
            ("FMZ3", "Days Open"),
            ("FMZ3", "Age Bucket"),
            ("_Measures", "Open Amount", "measure"),
        ],
    )
    return p


def page_program(slug, label, program, accent):
    p = Page(slug, label, filters=[categorical_filter("Account", "Program", program)])
    p.chrome()
    subtitle(p, f"{label} program: funding, execution and open commitments.")

    filter_row(
        p,
        [
            ("sl_view", "View", "View", "Funding view", True),
            ("sl_fy", "FY", "FY Label", "Fiscal year", False),
            ("sl_dpc", "DPC", "DPC Name", "DPC", False),
        ],
    )

    kpi_row(
        p,
        140,
        [
            ("k1", "Level", "Funding level", accent),
            ("k2", "Execution", "Execution", T["text"]),
            ("k3", "Balance", "Balance", T["good"]),
            ("k4", "% Executed", "Percent executed", T["accent"]),
            ("k5", "Open Amount", "Open commitments", T["warn"]),
        ],
    )

    p.chart(
        "columnChart",
        "c1",
        X0,
        248,
        (CW - GAP) / 2,
        232,
        "Execution by fiscal month",
        category=("Fiscal Month", "Month Short"),
        values=("Obligations", "Disbursements"),
    )
    p.chart(
        "barChart",
        "c2",
        X0 + (CW - GAP) / 2 + GAP,
        248,
        (CW - GAP) / 2,
        232,
        "Execution by TDC",
        category=("DPC", "TDC Name"),
        values=("Spend",),
        sort_desc=True,
    )
    p.table(
        "t1",
        X0,
        492,
        CW,
        212,
        f"{label} detail",
        [
            ("DPC", "DPC"),
            ("DPC", "DPC Name"),
            ("DPC", "TDC Name"),
            ("_Measures", "Level", "measure"),
            ("_Measures", "Obligations", "measure"),
            ("_Measures", "Disbursements", "measure"),
            ("_Measures", "Execution", "measure"),
            ("_Measures", "Balance", "measure"),
            ("_Measures", "Open Amount", "measure"),
        ],
    )
    return p


def pages():
    return [
        page_home(),
        page_sof(),
        page_spend_plans(),
        page_unliquidated(),
        page_program("idt", "IDT", "IDT", "#4F46E5"),
        page_program("at", "AT", "AT", "#16A34A"),
        page_program("schools", "Schools", "Schools", "#9333EA"),
        page_program("mob", "Mob", "Mob", "#BE123C"),
    ]


# --------------------------------------------------------------------------
# Writers
# --------------------------------------------------------------------------
def dump(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


def report_json():
    return {
        "$schema": f"{SCHEMA_BASE}/report/{REPORT_VER}/schema.json",
        "themeCollection": {
            "baseTheme": {
                "name": "CY24SU10",
                "reportVersionAtImport": {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"},
                "type": "SharedResources",
            },
            "customTheme": {
                "name": "G3.json",
                "reportVersionAtImport": {"visual": "2.1.0", "report": "2.1.0", "page": "2.0.0"},
                "type": "RegisteredResources",
            },
        },
        "resourcePackages": [
            {
                "name": "SharedResources",
                "type": "SharedResources",
                "items": [
                    {"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}
                ],
            },
            {
                "name": "RegisteredResources",
                "type": "RegisteredResources",
                "items": [{"name": "G3.json", "path": "G3.json", "type": "CustomTheme"}],
            },
        ],
        "settings": {
            "useStylableVisualContainerHeader": True,
            "exportDataMode": "AllowSummarized",
            "defaultDrillFilterOtherVisuals": True,
            "allowChangeFilterTypes": True,
            "useEnhancedTooltips": True,
        },
    }


def emit(root, model_path="../G3 Dashboard.SemanticModel"):
    definition = os.path.join(root, "definition")
    pages_dir = os.path.join(definition, "pages")
    os.makedirs(pages_dir, exist_ok=True)

    # Wipe stale page folders.
    for existing in os.listdir(pages_dir):
        full = os.path.join(pages_dir, existing)
        if os.path.isdir(full):
            shutil.rmtree(full)

    dump(
        os.path.join(root, "definition.pbir"),
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byPath": {"path": model_path}},
        },
    )
    dump(
        os.path.join(definition, "version.json"),
        {"$schema": f"{SCHEMA_BASE}/versionMetadata/{VERSION_META}/schema.json", "version": "2.0.0"},
    )
    dump(os.path.join(definition, "report.json"), report_json())

    order = []
    all_pages = pages()
    for p in all_pages:
        order.append(p.slug)
        base = os.path.join(pages_dir, p.slug)
        dump(os.path.join(base, "page.json"), p.to_json())
        for v in p.visuals:
            dump(os.path.join(base, "visuals", v["name"], "visual.json"), v)

    dump(
        os.path.join(pages_dir, "pages.json"),
        {
            "$schema": f"{SCHEMA_BASE}/pagesMetadata/{PAGES_VER}/schema.json",
            "pageOrder": order,
            "activePageName": order[0],
        },
    )

    theme_path = os.path.join(root, "StaticResources", "RegisteredResources", "G3.json")
    os.makedirs(os.path.dirname(theme_path), exist_ok=True)
    theme.write(theme_path)

    return len(all_pages), sum(len(p.visuals) for p in all_pages)


if __name__ == "__main__":
    import sys

    root = sys.argv[1] if len(sys.argv) > 1 else "G3 Dashboard.Report"
    n_pages, n_visuals = emit(root)
    print(f"wrote {n_pages} pages and {n_visuals} visuals into {root}")
