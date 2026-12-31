"""Machining intent and compatible template families. No NX installation needed."""

from __future__ import annotations

import re
from typing import Any


_FIXED = ("mill_planar", "mill_contour", "hole_making", "drill")
FAMILIES = {
    "turning": ("turning", "centerline"),
    "3-axis": _FIXED,
    "3+1": _FIXED,
    "3+2": _FIXED,
    "4-axis-simultaneous": ("mill_rotary", "mill_multi-axis"),
    "5-axis-simultaneous": ("mill_multi-axis", "mill_multi_blade"),
}
_GUIDANCE = {
    "turning": "Select a turning MCS, spindle, blank, cut region, holder and insert. Check feed per revolution.",
    "3-axis": "Keep the cutting direction fixed. Check the stock, work offset and tool reach.",
    "3+1": "Use an oriented MCS per index reachable on one rotary axis. Check retracts between indexes.",
    "3+2": "Use fixed tool axes on oriented setups. Check both indexing axes and clearance between positions.",
    "4-axis-simultaneous": "Use rotary geometry or a single-axis constrained strategy. Verify the rotary centerline.",
    "5-axis-simultaneous": "Prepare drive geometry and variable tool-axis control. Check limits and singularities.",
}
_PATTERNS = {
    "turning": r"数控车|车削|车床(?:加工|程序|编程|\s*g(?:7[016]|92)\b)|粗车|精车|车槽|切槽车|车螺纹|车铣复合|车外圆|车端面|车内孔|"
               r"\b(?:turning|turn-mill|mill-turn|lathe (?:programming|machining|toolpath)|cnc lathe)\b",
    "3-axis": r"(?:三|3)轴(?:铣|加工|编程|数控|联动|刀路|定轴|开粗|[，,、。]|$)|"
              r"\b(?:three|3)[ -]?axis (?:mill|machin|cnc|tool|program)",
    "3+1": r"(?<!\d)3\s*\+\s*1(?!\d)|(?:四|4)轴(?:定位|定轴|分度)|indexed (?:four|4)[ -]axis",
    "3+2": r"(?<!\d)3\s*\+\s*2(?!\d)|(?:五|5)轴(?:定位|定轴|分度)|indexed (?:five|5)[ -]axis",
    "4-axis-simultaneous": r"(?:四|4)轴(?:连续)?联动|旋转铣削|四轴旋转|simultaneous (?:four|4)[ -]axis|"
                           r"(?:four|4)[ -]axis simultaneous|rotary milling",
    "5-axis-simultaneous": r"(?:五|5)轴(?:连续)?联动|simultaneous (?:five|5)[ -]axis|"
                           r"(?:five|5)[ -]axis simultaneous|variable[ -]axis milling",
}


def matching_modes(prompt: str) -> dict[str, str]:
    """Avoid inferring simultaneous motion from a bare machine axis count."""
    prompt = re.sub(r"(?<=[三四五3-5])\s*轴\s*", "轴", prompt.casefold())
    if re.search(r"建模|有限元|应力分析|模型设计|\bmodel\b|stress analysis|\bfea\b", prompt) and not re.search(
        r"编程|刀路|车削|铣削|加工程序|toolpath|machining|programming", prompt
    ):
        return {}
    # A sum in a dimension or drawing is not an indexing request.
    if not re.search(r"加工|铣|刀路|定位|分度|定轴|编程|联动|machining|milling|indexed|toolpath|^\s*3\s*\+\s*[12]\s*$", prompt):
        prompt = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", " plus ", prompt)
    return {mode: match.group() for mode, pattern in _PATTERNS.items() if (match := re.search(pattern, prompt))}


def modes(templates: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """Distinguish known families from operation names actually loaded by this CAM session."""
    result = {}
    for mode, families in FAMILIES.items():
        entry: dict[str, Any] = {"templateTypes": list(families), "guidance": _GUIDANCE[mode]}
        if templates is not None:
            entry["activeTemplates"] = {
                family: [name for name in templates[family] if name != "DOCUMENTATION"
                         and not name.endswith(("_CONTROL", "_USER"))]
                for family in families if family in templates
            }
        result[mode] = entry
    return result
