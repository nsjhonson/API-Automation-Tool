#!/usr/bin/env python3
"""
API Automation Tool
- Reads endpoints from config.json
- Sends requests with retries and timeout
- Validates JSON responses for expected keys or JSON Schema (if provided)
- Logs results to console and a log file
- Optionally saves full responses to files
"""

import os
import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from jsonschema import validate as jsonschema_validate, ValidationError

# ---------- Utilities ----------

def setup_logging(log_file: str):
    logger = logging.getLogger("api_automation")
    logger.setLevel(logging.DEBUG)

    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch_formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", "%H:%M:%S")
    ch.setFormatter(ch_formatter)

    # File handler
    fh = logging.FileHandler(log_file)
    fh.setLevel(logging.DEBUG)
    fh_formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    fh.setFormatter(fh_formatter)

    # Avoid duplicate handlers if called multiple times
    if not logger.handlers:
        logger.addHandler(ch)
        logger.addHandler(fh)

    return logger

def load_config(path: str = "config.json") -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def make_session(max_retries:int, backoff_factor:float, status_forcelist=(500,502,503,504)):
    session = requests.Session()
    retries = Retry(
        total=max_retries,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist,
        allowed_methods=frozenset(["GET","POST","PUT","DELETE","PATCH","OPTIONS"])
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session

def pretty_filename(name: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{timestamp}_{safe}.json"

# ---------- Validation ----------

def validate_json_keys(data: Dict[str, Any], keys: List[str]) -> Optional[str]:
    missing = [k for k in keys if k not in data]
    if missing:
        return f"Missing keys: {missing}"
    return None

def validate_with_schema(data: Any, schema: Dict[str, Any]) -> Optional[str]:
    try:
        jsonschema_validate(instance=data, schema=schema)
        return None
    except ValidationError as e:
        return f"Schema validation error: {e.message}"

# ---------- Core Runner ----------

def run_endpoint(session: requests.Session, cfg: Dict[str, Any], default_headers: Dict[str,str], logger: logging.Logger, global_cfg: Dict[str,Any]):
    name = cfg.get("name", cfg.get("url", "endpoint"))
    method = cfg.get("method", "GET").upper()
    url = cfg["url"]
    headers = {**default_headers, **(cfg.get("headers") or {})}
    params = cfg.get("params") or {}
    body = cfg.get("body")
    expected_status = cfg.get("expected_status")
    expected_keys = cfg.get("expected_keys") or []
    schema = cfg.get("schema")
    timeout = global_cfg.get("timeout_seconds", 10)

    logger.info(f"Running: {name} -> {method} {url}")
    try:
        if method in ("GET", "DELETE"):
            resp = session.request(method, url, headers=headers, params=params, timeout=timeout)
        else:
            resp = session.request(method, url, headers=headers, params=params, json=body, timeout=timeout)
    except requests.RequestException as e:
        logger.error(f"[{name}] Request failed: {e}")
        return {"name": name, "status": "failed", "error": str(e)}

    result = {
        "name": name,
        "url": url,
        "method": method,
        "http_status": resp.status_code,
        "ok": resp.ok,
        "elapsed": resp.elapsed.total_seconds()
    }

    # Status code check
    if expected_status is not None and resp.status_code != expected_status:
        logger.warning(f"[{name}] Expected status {expected_status}, got {resp.status_code}")

    # Try parse JSON
    content_type = resp.headers.get("Content-Type", "")
    text = resp.text
    json_body = None
    if "application/json" in content_type or resp.text.strip().startswith("{") or resp.text.strip().startswith("["):
        try:
            json_body = resp.json()
            result["json"] = json_body
        except ValueError:
            logger.error(f"[{name}] Response claimed JSON but parsing failed.")
            result["parse_error"] = "invalid_json"

    # Validate expected keys
    if json_body is not None and expected_keys:
        if isinstance(json_body, dict):
            vk = validate_json_keys(json_body, expected_keys)
            if vk:
                logger.error(f"[{name}] {vk}")
                result["validation_error"] = vk
            else:
                logger.info(f"[{name}] Expected keys present.")
        else:
            logger.error(f"[{name}] JSON response is not an object (dict).")
            result["validation_error"] = "not_object"

    # Validate with schema if provided
    if json_body is not None and schema:
        vs = validate_with_schema(json_body, schema)
        if vs:
            logger.error(f"[{name}] {vs}")
            result["schema_error"] = vs
        else:
            logger.info(f"[{name}] Schema validation passed.")

    return result

# ---------- Main ----------

def main():
    cfg = load_config("config.json")
    log_file = cfg.get("log_file", "api_automation.log")
    logger = setup_logging(log_file)

    os.makedirs(cfg.get("responses_folder", "responses"), exist_ok=True)

    logger.info("API Automation Tool started.")
    default_headers = cfg.get("default_headers") or {}
    max_retries = cfg.get("max_retries", 3)
    backoff_factor = cfg.get("backoff_factor", 1.0)

    session = make_session(max_retries=max_retries, backoff_factor=backoff_factor)

    endpoints = cfg.get("endpoints", [])
    results = []

    for ep in endpoints:
        try:
            res = run_endpoint(session, ep, default_headers, logger, cfg)
            results.append(res)
            # Save response if requested
            if cfg.get("save_responses", True) and res.get("json") is not None:
                filename = os.path.join(cfg.get("responses_folder", "responses"), pretty_filename(ep.get("name", ep.get("url", "resp"))))
                with open(filename, "w", encoding="utf-8") as f:
                    json.dump({
                        "meta": {
                            "name": ep.get("name"),
                            "url": ep.get("url"),
                            "method": ep.get("method"),
                            "timestamp": datetime.now().isoformat()
                        },
                        "response": res.get("json")
                    }, f, indent=2)
                logger.debug(f"[{ep.get('name')}] Saved response to {filename}")
        except Exception as e:
            logger.exception(f"Unexpected error while processing endpoint {ep.get('name')}: {e}")
            results.append({"name": ep.get("name"), "status": "error", "error": str(e)})

    # Summary
    logger.info("Run completed. Summary:")
    for r in results:
        status = "OK" if r.get("ok") else "FAILED"
        logger.info(f" - {r.get('name')}: {r.get('http_status')} | {r.get('elapsed', 'N/A')}s | {status}")

    # Save run summary
    summary_file = f"run_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump({"time": datetime.now().isoformat(), "results": results}, f, indent=2)
    logger.info(f"Saved summary to {summary_file}")

if __name__ == "__main__":
    main()
