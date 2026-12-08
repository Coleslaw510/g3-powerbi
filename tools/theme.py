"""The G3 report theme, translated from src/base.css in g3-dashboard."""

import json

TOKENS = {
    "bg": "#F4F6FA",
    "panel": "#FFFFFF",
    "panel2": "#F8FAFC",
    "line": "#E3E8F0",
    "line2": "#EEF2F7",
    "text": "#0F172A",
    "muted": "#64748B",
    "soft": "#94A3B8",
    "accent": "#2563EB",
    "accent2": "#1D4ED8",
    "navy": "#1E3A8A",
    "good": "#15803D",
    "warn": "#B45309",
    "bad": "#B91C1C",
}

# G3.COLORS from core.js: commit, oblig, disb, remain, tdp, afp, allot, plan,
# then the per-page accents.
SERIES = [
    "#F59E0B",
    "#3B82F6",
    "#84CC16",
    "#B08968",
    "#C9A227",
    "#0EA5E9",
    "#94A3B8",
    "#D97706",
    "#4F46E5",
    "#16A34A",
    "#9333EA",
    "#BE123C",
]

T = TOKENS


def _solid(hex_color):
    return {"solid": {"color": hex_color}}


def build():
    return {
        "name": "G3 Dashboard",
        "dataColors": SERIES,
        "good": T["good"],
        "neutral": T["warn"],
        "bad": T["bad"],
        "maximum": T["navy"],
        "center": T["muted"],
        "minimum": T["line"],
        "background": T["panel"],
        "foreground": T["text"],
        "tableAccent": T["accent"],
        "secondaryBackground": T["panel2"],
        "textClasses": {
            "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 24, "color": T["text"]},
            "title": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": T["text"]},
            "header": {"fontFace": "Segoe UI Semibold", "fontSize": 10, "color": T["muted"]},
            "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": T["muted"]},
        },
        "visualStyles": {
            "*": {
                "*": {
                    "background": [
                        {"show": True, "color": _solid(T["panel"]), "transparency": 0}
                    ],
                    "border": [
                        {"show": True, "color": _solid(T["line"]), "radius": 12}
                    ],
                    "dropShadow": [{"show": True, "preset": "BottomRight"}],
                    "title": [
                        {
                            "show": True,
                            "fontColor": _solid(T["text"]),
                            "fontSize": 11,
                            "fontFamily": "Segoe UI Semibold",
                            "alignment": "left",
                            "background": _solid(T["panel"]),
                        }
                    ],
                    "visualHeader": [{"show": False}],
                    "padding": [{"top": 8, "bottom": 8, "left": 10, "right": 10}],
                    "categoryAxis": [
                        {
                            "show": True,
                            "fontSize": 9,
                            "fontColor": _solid(T["muted"]),
                            "gridlineShow": False,
                            "showAxisTitle": False,
                        }
                    ],
                    "valueAxis": [
                        {
                            "show": True,
                            "fontSize": 9,
                            "fontColor": _solid(T["soft"]),
                            "gridlineColor": _solid(T["line2"]),
                            "gridlineThickness": 1,
                            "showAxisTitle": False,
                        }
                    ],
                    "legend": [
                        {
                            "show": True,
                            "position": "Top",
                            "fontSize": 9,
                            "fontColor": _solid(T["muted"]),
                            "showTitle": False,
                        }
                    ],
                }
            },
            "page": {
                "*": {
                    "background": [{"color": _solid(T["bg"]), "transparency": 0}],
                    "outspace": [{"color": _solid(T["bg"]), "transparency": 0}],
                }
            },
            "tableEx": {
                "*": {
                    "grid": [
                        {
                            "gridVertical": False,
                            "gridHorizontal": True,
                            "gridHorizontalColor": _solid(T["line2"]),
                            "rowPadding": 6,
                        }
                    ],
                    "columnHeaders": [
                        {
                            "fontColor": _solid(T["muted"]),
                            "backColor": _solid(T["panel2"]),
                            "fontSize": 9,
                            "bold": True,
                        }
                    ],
                    "values": [{"fontColor": _solid(T["text"]), "fontSize": 9}],
                }
            },
            "slicer": {
                "*": {
                    "header": [
                        {"show": True, "fontColor": _solid(T["muted"]), "textSize": 9}
                    ],
                    "items": [{"fontColor": _solid(T["text"]), "textSize": 9}],
                }
            },
        },
    }


def write(path):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(build(), fh, indent=2)
        fh.write("\n")
