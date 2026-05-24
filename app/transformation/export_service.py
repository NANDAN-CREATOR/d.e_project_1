"""app/transformation/export_service.py — writes pipeline output to output/ folder."""
import csv, json, os
from datetime import datetime
from typing import Any, Dict, List

OUTPUT_DIR = "output"

def _ensure(path):
    os.makedirs(path, exist_ok=True)
    return path

def _str(val):
    if val is None: return ""
    if isinstance(val, bool): return str(val).lower()
    if isinstance(val, datetime): return val.isoformat()
    return str(val)

def export_csv(records: List[Dict[str, Any]], layer: str, table: str, ticker: str = None) -> str:
    if not records: return None
    date_str  = datetime.utcnow().strftime("%Y-%m-%d")
    sub       = f"ticker={ticker}" if ticker else f"date={date_str}"
    dir_path  = _ensure(os.path.join(OUTPUT_DIR, layer, table, sub))
    file_path = os.path.join(dir_path, "part-0001.csv")
    rows      = [{k: _str(v) for k, v in r.items()} for r in records]
    with open(file_path, "w", newline="", encoding="utf-8") as f:
        fields = list(dict.fromkeys(k for row in rows for k in row.keys()))
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: row.get(k, "") for k in fields} for row in rows)
    return file_path

def export_json(data: Any, report_type: str) -> str:
    dir_path  = _ensure(os.path.join(OUTPUT_DIR, "reports"))
    ts        = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    file_path = os.path.join(dir_path, f"{report_type}_{ts}.json")
    def _ser(obj):
        if isinstance(obj, datetime): return obj.isoformat()
        return str(obj)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=_ser)
    return file_path

def list_output_files() -> Dict[str, List[str]]:
    result = {}
    if not os.path.exists(OUTPUT_DIR): return result
    for root, dirs, files in os.walk(OUTPUT_DIR):
        for file in files:
            full_path = os.path.join(root, file)
            rel_path  = os.path.relpath(full_path, OUTPUT_DIR)
            layer     = rel_path.split(os.sep)[0]
            result.setdefault(layer, []).append(rel_path)
    return result
