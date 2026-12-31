from pathlib import Path
"""RECORD_EXAMPLES=examples.json pytest && python -m scripts.gen_api_docs examples.json"""
import json
import re
import sys
from app.main import app

spec = app.openapi()
examples = json.load(open(sys.argv[1]))


# Limits are wide enough that module capability fields, coverage and verdict triggers are not cut from examples.
# Long strings are still shortened so the documentation stays readable.
def short(value, depth=0):
    if isinstance(value, dict):
        return {k: short(v, depth + 1) for k, v in list(value.items())[:40]} if depth < 6 else "…"
    if isinstance(value, list):
        return [short(v, depth + 1) for v in value[:5]]
    return value[:160] + "…" if isinstance(value, str) and len(value) > 160 else value


def resolve(schema, depth=0):
    """Small example built from a JSON schema, for routes without a recorded body."""
    if "$ref" in schema:
        schema = spec["components"]["schemas"][schema["$ref"].split("/")[-1]]
    if "anyOf" in schema:
        return resolve(schema["anyOf"][0], depth)
    if "enum" in schema:
        return schema["enum"][0]
    if schema.get("type") == "object" and "properties" in schema and depth < 3:
        return {k: resolve(v, depth + 1) for k, v in schema["properties"].items()}
    return {"string": "string", "integer": 1, "number": 0.5, "boolean": False, "array": []}.get(schema.get("type"), {})


lines = ["# API documentation", "", "Generated from OpenAPI and the test run. Long values are shortened.",
         "Full schemas: `/docs` and `docs/openapi.json`."]
for path, methods in spec["paths"].items():
    for method, op in methods.items():
        key = f"{method.upper()} {path}"
        pattern = re.sub(r"\{\w+\}", "{id}", key)
        found = examples.get(pattern, {})
        lines += ["", f"## {key}", op.get("description", "")]
        query = [p["name"] for p in op.get("parameters", []) if p["in"] == "query"]
        if query:
            lines.append("Query: " + ", ".join(query))
        content = op.get("requestBody", {}).get("content", {})
        for mime, body in content.items():
            request = found.get("request") or resolve(body["schema"])
            lines += [f"Request ({mime}):", "```json", json.dumps(short(request)), "```"]
        if found.get("response"):
            lines += ["Response:", "```json", json.dumps(short(found["response"])), "```"]
        else:
            lines.append("Response: no recorded example; see `/docs` for this route's schema or file type.")
preamble = Path("docs/API_PREAMBLE.md").read_text() if Path("docs/API_PREAMBLE.md").exists() else ""
first_route = next(i for i, line in enumerate(lines) if line.startswith("## "))
body = "\n".join(lines[:first_route]) + "\n" + preamble + "\n" + "\n".join(lines[first_route:]) + "\n"
open("docs/API_DOCUMENTATION.md", "w").write(body)
json.dump(spec, open("docs/openapi.json", "w"), indent=1)
