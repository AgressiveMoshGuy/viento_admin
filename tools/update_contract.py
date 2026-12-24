"""Собирает catalog_admin/api_contract.json из openapi.yaml каталога.

В файл попадает только то, что админка вызывает. Если вызова нет в openapi.yaml, скрипт падает.
Запуск: make contract OPENAPI=../viento/openapi.yaml
"""

import json
import os
import sys
from pathlib import Path

import django
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from catalog_admin.test_api_contract import CONTRACT, client_calls  # noqa: E402

spec = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8"))


def resolve(node):
    while "$ref" in node:
        target = spec
        for key in node["$ref"].removeprefix("#/").split("/"):
            target = target[key]
        node = target
    return node


contract = {}
for call in client_calls():
    operation = spec["paths"].get(call.path, {}).get(call.method.lower())
    if operation is None:
        sys.exit(f"В openapi.yaml нет {call.method} {call.path}")
    query = [resolve(parameter) for parameter in operation.get("parameters", [])]
    entry = {"query": sorted(parameter["name"] for parameter in query if parameter["in"] == "query")}
    if "requestBody" in operation:
        schema = resolve(resolve(operation["requestBody"])["content"]["application/json"]["schema"])
        entry["required"] = sorted(schema.get("required", []))
        entry["fields"] = {name: resolve(field).get("enum") for name, field in sorted(schema["properties"].items())}
    contract[f"{call.method} {call.path}"] = entry

CONTRACT.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"{CONTRACT.name}: {len(contract)} ручек")
