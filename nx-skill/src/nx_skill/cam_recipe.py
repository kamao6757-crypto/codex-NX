"""Shared CLI/MCP recipe contract, validated before starting an NX process."""

from __future__ import annotations

import math
from typing import Any

from .cam_modes import FAMILIES
from .contracts import InvalidArgument

_TEXT = {"type": "string", "minLength": 1}
_POSITIVE = {"type": "number", "exclusiveMinimum": 0}
_VECTOR = {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "number"}}
_AXIS = {"type": "string", "enum": ["X", "Y", "Z"]}
UNITS = {"type": "string", "enum": ["mm", "in"]}
NAMES = {"type": "array", "minItems": 1, "uniqueItems": True, "items": _TEXT}
_CREATE = ("name", "templateType", "templateSubtype", "program", "method", "tool", "geometry")
_PARAMETERS = {
    "feedPerMinute": _POSITIVE,
    "feedPerRevolution": _POSITIVE,
    "spindleRpm": _POSITIVE,
    "depthPerCut": _POSITIVE,
    "partStock": {"type": "number", "minimum": 0},
    "floorStock": {"type": "number", "minimum": 0},
    "fixedToolAxis": {**_VECTOR, "description": "Absolute tool direction for fixed-axis milling."},
}
_OPTIONS = {
    "mode": {"type": "string", "enum": list(FAMILIES)},
    "parameters": {
        "type": "object", "minProperties": 1, "additionalProperties": False, "properties": _PARAMETERS,
        "description": "Requires recipe units. Supply one feed unit. Unsupported NX builders fail explicitly.",
    },
}
CAM_OPERATION_SCHEMA = {
    "type": "object",
    "oneOf": [
        {
            "properties": {"operation": _TEXT, **_OPTIONS},
            "required": ["operation"], "additionalProperties": False,
        },
        {
            "properties": {
                **{field: _TEXT for field in _CREATE}, **_OPTIONS,
                "rotaryAxis": {**_AXIS, "description": "MCS rotation axis for ROTARY_ROUGHING or ROTARY_FLOOR."},
                "cutAreaFaces": {**NAMES, "description": "Face journal identifiers on local solids."},
            },
            "required": list(_CREATE), "additionalProperties": False,
        },
    ],
}
_TOOL = {
    "name": _TEXT, "type": {"type": "string", "enum": ["MILL", "BALL_MILL"]},
    "diameter": _POSITIVE, "length": _POSITIVE, "fluteLength": _POSITIVE,
    "flutes": {"type": "integer", "minimum": 1},
}
_NUMBER = {"type": "integer", "minimum": 1, "description": "Explicit NX tool number for this setup."}
_INSERT = {
    "name": _TEXT,
    "type": {"type": "string", "description": "Active NX turning insert template, e.g. OD_80_L."},
}
_SETUP = {
    "partBody": _TEXT, "blankBody": _TEXT, "origin": _VECTOR, "xAxis": _VECTOR, "zAxis": _VECTOR,
    "program": _TEXT, "method": _TEXT, "geometry": _TEXT,
    "tools": {
        "type": "array", "minItems": 1,
        "items": {"type": "object", "oneOf": [
            {"properties": {**tool, "number": _NUMBER}, "required": list(tool), "additionalProperties": False}
            for tool in (_TOOL, _INSERT)
        ]},
    },
}
SETUP_SCHEMA = {
    "type": "object", "required": list(_SETUP), "additionalProperties": False,
    "properties": {**_SETUP, "type": {"type": "string", "enum": ["milling", "turning"]},
                   "rotaryAxis": _AXIS, "floorFaces": NAMES},
    "description": "New setup on two local solids. Default milling. Use rotaryAxis + floorFaces for ROTARY_GEOM.",
}


def text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise InvalidArgument(f"{field} must be a non-empty string.")
    return value


def names(values: object, field: str) -> list[str]:
    if not isinstance(values, list) or not values:
        raise InvalidArgument(f"{field} must be a non-empty array of names.")
    if len({text(value, field).casefold() for value in values}) != len(values):
        raise InvalidArgument(f"Duplicate name in {field}.")
    return values


def _number(value: Any, field: str, *, minimum: float | None = None) -> float:
    if type(value) not in (int, float) or abs(value) > 1e308 or not math.isfinite(value):
        raise InvalidArgument(f"{field} must be a finite number.")
    if minimum is not None and value < minimum:
        raise InvalidArgument(f"{field} must be at least {minimum}.")
    return float(value)


def _vector(value: Any, field: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        raise InvalidArgument(f"{field} must contain three coordinates.")
    xyz = [_number(v, field) for v in value]
    if field == "origin":
        return xyz
    length = math.hypot(*xyz)
    if length < 1e-12 or not math.isfinite(length):
        raise InvalidArgument(f"{field} must be a nonzero direction.")
    return [v / length for v in xyz]


def _parameters(value: Any, mode: str | None) -> dict[str, Any]:
    if not isinstance(value, dict) or not value or not value.keys() <= _PARAMETERS.keys():
        raise InvalidArgument(f"Expected one or more CAM parameters from {', '.join(_PARAMETERS)}.")
    if {"feedPerRevolution", "feedPerMinute"} <= value.keys():
        raise InvalidArgument("Specify only one of feedPerRevolution and feedPerMinute.")
    result = {}
    for key, entry in value.items():
        if key == "fixedToolAxis":
            if mode and mode not in ("3-axis", "3+1", "3+2"):
                raise InvalidArgument("fixedToolAxis requires a fixed-axis milling operation.")
            result[key] = _vector(entry, key)
        else:
            result[key] = _number(entry, key, minimum=0)
            if result[key] == 0 and key not in ("partStock", "floorStock"):
                raise InvalidArgument(f"{key} must be positive.")
    return result


def operations(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise InvalidArgument("operations must be a non-empty array of CAM operations.")
    result = []
    seen = set()
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise InvalidArgument(f"Operation {index} must be an object.")
        schema = CAM_OPERATION_SCHEMA["oneOf"][0 if "operation" in item else 1]
        if not set(schema["required"]) <= item.keys() <= schema["properties"].keys():
            raise InvalidArgument(f"Operation {index} needs either 'operation' or the creation fields {', '.join(_CREATE)}.")
        spec = {key: text(item[key], key) for key in schema["required"]}
        name = spec.get("operation") or spec["name"]
        if name.casefold() in seen:
            raise InvalidArgument(f"Duplicate requested CAM operation name: {name!r}.")
        seen.add(name.casefold())
        if "mode" in item:
            mode = spec["mode"] = text(item["mode"], "mode")
            if mode not in FAMILIES:
                raise InvalidArgument(f"Unsupported machining mode {mode!r}. Choose from {', '.join(FAMILIES)}.")
            if "templateType" in spec and spec["templateType"] not in FAMILIES[mode]:
                raise InvalidArgument(f"{mode} requires a template from {', '.join(FAMILIES[mode])}.")
        if "rotaryAxis" in item:
            if (spec["templateType"] != "mill_rotary" or item["rotaryAxis"] not in _AXIS["enum"]
                    or spec["templateSubtype"] not in ("ROTARY_ROUGHING", "ROTARY_FLOOR")):
                raise InvalidArgument("rotaryAxis requires X, Y or Z on rotary roughing or floor finishing.")
            spec["rotaryAxis"] = item["rotaryAxis"]
        if "parameters" in item:
            spec["parameters"] = _parameters(item["parameters"], spec.get("mode"))
        if "cutAreaFaces" in item:
            spec["cutAreaFaces"] = names(item["cutAreaFaces"], "cutAreaFaces")
        result.append(spec)
    return result


def setup(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not _SETUP.keys() <= value.keys() <= SETUP_SCHEMA["properties"].keys():
        raise InvalidArgument(f"setup requires {', '.join(_SETUP)}. Optional fields are type, rotaryAxis and floorFaces.")
    result = {key: text(value[key], key) for key in ("partBody", "blankBody", "program", "method", "geometry")}
    result["type"] = value.get("type", "milling")
    if result["type"] not in ("milling", "turning"):
        raise InvalidArgument("setup.type must be milling or turning.")
    turning = result["type"] == "turning"
    if result["partBody"] == result["blankBody"]:
        raise InvalidArgument("The target and blank must be separate solids.")
    for key in ("origin", "xAxis", "zAxis"):
        result[key] = _vector(value[key], key)
    if abs(sum(a * b for a, b in zip(result["xAxis"], result["zAxis"]))) > 1e-6:
        raise InvalidArgument("setup.xAxis and setup.zAxis must be perpendicular.")
    if "rotaryAxis" in value or "floorFaces" in value:
        if turning:
            raise InvalidArgument("Set the turning spindle using zAxis. Rotary floor geometry is for milling.")
        if value.get("rotaryAxis") not in _AXIS["enum"]:
            raise InvalidArgument("Rotary setup requires rotaryAxis X, Y or Z.")
        result["rotaryAxis"] = value["rotaryAxis"]
        result["floorFaces"] = names(value.get("floorFaces"), "floorFaces")
    if not isinstance(value["tools"], list) or not value["tools"]:
        raise InvalidArgument("setup.tools must be a non-empty array.")
    tool_numbers = set()
    for tool in value["tools"]:
        if not isinstance(tool, dict):
            raise InvalidArgument("Every setup tool must be an object.")
        fields = tool.keys() - {"number"}
        if "number" in tool:
            number = tool["number"]
            if type(number) is not int or number <= 0 or number in tool_numbers:
                raise InvalidArgument("Tool numbers must be distinct positive integers.")
            tool_numbers.add(number)
        if turning:
            if fields != _INSERT.keys():
                raise InvalidArgument("Turning tools require name and type (NX turning insert template).")
            text(tool["type"], "turning tool type")
            continue
        if fields != _TOOL.keys() or tool["type"] not in _TOOL["type"]["enum"]:
            raise InvalidArgument(f"MILL or BALL_MILL tools require {', '.join(_TOOL)}.")
        if type(tool["flutes"]) is not int or tool["flutes"] < 1:
            raise InvalidArgument("flutes must be a positive integer.")
        if any(_number(tool[k], k) <= 0 for k in ("diameter", "length", "fluteLength")) or (
            tool["fluteLength"] > tool["length"]
        ):
            raise InvalidArgument("Tool dimensions must be positive and fluteLength must not exceed length.")
    names([tool["name"] for tool in value["tools"]], "tool names")
    result["tools"] = value["tools"]
    return result
