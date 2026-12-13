"""The part of JSON Schema that tool inputs use: check it and make examples."""

import re
from typing import Any

TYPES = {"object", "array", "string", "integer", "number", "boolean", "null"}
_FORMATS = {
    "uri": "https://example.com",
    "email": "a@example.com",
    "date": "2026-01-01",
    "date-time": "2026-01-01T00:00:00Z",
}


class CannotBuild(ValueError):
    """No example can be made for this schema."""


def problems(schema: Any, where: str = "inputSchema", top: bool = True) -> list[str]:
    if isinstance(schema, bool) and not top:
        return []
    if not isinstance(schema, dict):
        return [f"{where} is not an object"]
    found = []
    kind = schema.get("type")
    if top and kind != "object":
        found.append(f'{where}.type must be "object"')
    for name in kind if isinstance(kind, list) else [kind] if kind is not None else []:
        if name not in TYPES:
            found.append(f"{where}.type {name!r} does not exist")
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        return [*found, f"{where}.properties is not an object"]
    required = schema.get("required", [])
    if not isinstance(required, list) or not all(isinstance(name, str) for name in required):
        found.append(f"{where}.required is not a list of names")
    elif top:
        found += [
            f"{where}.required names {name!r}, which is not a property"
            for name in required
            if name not in properties
        ]
    if "enum" in schema and not (isinstance(schema["enum"], list) and schema["enum"]):
        found.append(f"{where}.enum is not a filled list")
    if isinstance(schema.get("pattern"), str):
        try:
            re.compile(schema["pattern"])
        except re.error as error:
            found.append(f"{where}.pattern is broken: {error}")
    for name, child in properties.items():
        found += problems(child, f"{where}.{name}", False)
    if "items" in schema:
        found += problems(schema["items"], f"{where}[]", False)
    return found


def example(schema: Any, root: Any = None, depth: int = 0) -> Any:
    """A small value that fits the schema."""
    root = schema if root is None else root
    if depth > 20:
        raise CannotBuild("the schema contains itself")
    if not isinstance(schema, dict) or not schema:
        return "example"
    for key in ("default", "const"):
        if key in schema:
            return schema[key]
    for key in ("examples", "enum"):
        if schema.get(key):
            return schema[key][0]
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].removeprefix("#").strip("/").split("/"):
            if not isinstance(target, dict) or part not in target:
                raise CannotBuild(f"can't follow {schema['$ref']}")
            target = target[part]
        return example(target, root, depth + 1)
    for key in ("anyOf", "oneOf"):
        if schema.get(key):
            return example(schema[key][0], root, depth + 1)
    if "allOf" in schema or "pattern" in schema:
        raise CannotBuild("allOf and pattern need your own input")
    kind = schema.get("type", "object" if "properties" in schema else "string")
    kind = kind[0] if isinstance(kind, list) else kind
    if kind == "object":
        properties = schema.get("properties", {})
        return {
            name: example(properties.get(name, {}), root, depth + 1) for name in schema.get("required", [])
        }
    if kind == "array":
        return [example(schema.get("items", {}), root, depth + 1) for _ in range(schema.get("minItems", 0))]
    if kind in ("integer", "number"):
        if "exclusiveMinimum" in schema:
            return schema["exclusiveMinimum"] + 1
        return schema.get("minimum", min(1, schema.get("maximum", 1)))
    if kind == "string":
        text = _FORMATS.get(schema.get("format", ""), "example").ljust(schema.get("minLength", 0), "x")
        return text[: schema.get("maxLength", len(text))]
    return {"boolean": True, "null": None}.get(kind, "example")


def wrong_inputs(schema: dict[str, Any], valid: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Inputs that break the schema in one clear way each."""
    found = []
    properties = schema.get("properties", {})
    if schema.get("required"):
        name = schema["required"][0]
        found.append((f"without {name}", {key: value for key, value in valid.items() if key != name}))
    for name, rule in properties.items():
        kind = rule.get("type") if isinstance(rule, dict) else None
        if kind in ("string", "integer", "number", "boolean", "array"):
            found.append((f"with an object as {name}", {**valid, name: {"wrong": "type"}}))
            break
    return found
