#!/usr/bin/env python3
"""Exercise real APIs of the local telemetry Compose project."""
import argparse
import json
import os
from pathlib import Path
import runpy
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parent
APP = ROOT.parent / "telemetry-agent.py"
CORE = runpy.run_path(str(APP))
URLS = dict(opensearch="http://127.0.0.1:19200", prometheus="http://127.0.0.1:19090",
            loki="http://127.0.0.1:13100", jaeger="http://127.0.0.1:16696",
            zabbix="http://127.0.0.1:18081/api_jsonrpc.php")
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request(url, body=None, token=None, method=None, content_type="application/json"):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = content_type
        body = json.dumps(body).encode()
    req = urllib.request.Request(url, body, headers, method=method)
    try:
        with HTTP.open(req, timeout=8) as response:
            raw = response.read()
            return json.loads(raw) if raw and "json" in response.headers.get("Content-Type", "") else raw
    except urllib.error.HTTPError as exc:
        raise RuntimeError("{}: HTTP {} {}".format(url, exc.code, exc.read(400).decode(errors="replace"))) from None


def rpc(method, params, token=None):
    result = request(URLS["zabbix"], {"jsonrpc": "2.0", "method": method, "params": params, "id": 1},
                     token, content_type="application/json-rpc")
    if "error" in result:
        raise RuntimeError(method + ": " + result["error"].get("data", "API error"))
    return result["result"]


def wait_for(label, check, seconds=60):
    deadline = time.monotonic() + seconds
    while True:
        try:
            return check()
        except (OSError, RuntimeError, CORE["Problem"], AssertionError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(label + " timed out") from exc
            time.sleep(2)


def seed_zabbix(name):
    admin = wait_for("Zabbix", lambda: rpc("user.login", {"username": "Admin", "password": "zabbix"}))
    group = rpc("hostgroup.create", {"name": name}, admin)["groupids"][0]
    usergroup = rpc("usergroup.create", {"name": name, "hostgroup_rights": [{"id": group, "permission": 2}]},
                    admin)["usrgrpids"][0]
    role = rpc("role.get", {"filter": {"name": "User role"}}, admin)[0]["roleid"]
    user = rpc("user.create", {"username": name, "passwd": uuid.uuid4().hex, "roleid": role,
               "usrgrps": [{"usrgrpid": usergroup}]}, admin)["userids"][0]
    token_id = rpc("token.create", {"name": name, "userid": user}, admin)["tokenids"][0]
    os.environ["TELEMETRY_LAB_ZABBIX_TOKEN"] = rpc("token.generate", [token_id], admin)[0]["token"]
    host = rpc("host.create", {"host": name, "groups": [{"groupid": group}]}, admin)["hostids"][0]
    item = rpc("item.create", {"hostid": host, "name": "Checkout latency", "key_": "lab.latency",
               "type": 2, "value_type": 0, "delay": "0"}, admin)["itemids"][0]
    rpc("trigger.create", {"description": "Checkout latency above 0.5 seconds",
                           "expression": "last(/" + name + "/lab.latency)>0.5", "priority": 3}, admin)
    return host, item


def send_zabbix(name, instant):
    body = json.dumps({"request": "sender data", "data": [{
        "host": name, "key": "lab.latency", "value": "0.65", "clock": instant}],
        "clock": instant}).encode()
    with socket.create_connection(("127.0.0.1", 11051), timeout=8) as conn:
        conn.sendall(b"ZBXD\x01" + struct.pack("<Q", len(body)) + body)
        with conn.makefile("rb") as stream:
            assert stream.read(5) == b"ZBXD\x01"
            size = struct.unpack("<Q", stream.read(8))[0]
            reply = json.loads(stream.read(size))
    assert "processed: 1;" in reply.get("info", ""), reply


def seed(instant, name, trace, opensearch):
    ns = str(instant * 10**9)
    if opensearch:
        url = URLS["opensearch"] + "/" + name
        fields = {key: {"type": "keyword"} for key in ("service", "signature", "trace_id")}
        fields.update({"@timestamp": {"type": "date"}, "message": {"type": "text"}})
        request(url, {"mappings": {"properties": fields}}, method="PUT")
        for service in ("checkout", "other"):
            request(url + "/_doc?refresh=true", {"@timestamp": CORE["iso"](instant), "service": service,
                    "message": "database timeout", "signature": "timeout", "trace_id": trace, "environment": "prod"})
    request(URLS["loki"] + "/loki/api/v1/push", {"streams": [
        {"stream": {"service": key, "fixture": name}, "values": [[ns, text]]}
        for key, text in (("checkout", "database timeout trace_id=" + trace), ("other", "out of scope"))]})
    request("http://127.0.0.1:14318/v1/traces", {"resourceSpans": [{
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "checkout"}}]},
        "scopeSpans": [{"spans": [{"traceId": trace, "spanId": uuid.uuid4().hex[:16], "name": "checkout-db",
            "kind": 2, "startTimeUnixNano": ns, "endTimeUnixNano": str(int(ns) + 650000000)}]}]}]})


def seed_discovery(name, instant):
    mappings = {key: {"type": "keyword"} for key in ("component", "environment", "instance", "route")}
    mappings.update({"@timestamp": {"type": "date"}, "message": {"type": "text"}})
    rows = {"gateway": {"instance": "edge-01", "route": "/orders", "message":
                        "HTTP 502 POST /orders. Upstream orders-api, request_id=order-44"},
            "orders-api": {"instance": "api-01", "message":
                           "request_id=order-44. Redis GET timed out, target=redis-prod-03"},
            "redis": {"instance": "redis-prod-03", "message": "Rejected new connection: maxclients reached"}}
    for component, values in rows.items():
        url = URLS["opensearch"] + "/" + name + "-" + component
        request(url, {"mappings": {"properties": mappings}}, method="PUT")
        sample = dict(values, component=component, environment="prod")
        sample["@timestamp"] = CORE["iso"](instant)
        request(url + "/_doc?refresh=true", sample)
        if component == "redis":
            request(url + "/_doc?refresh=true", dict(sample, environment="staging", message="out of scope"))
    request(URLS["opensearch"] + "/" + name + "/_alias/" + name + "-alias", {}, method="PUT")


def verify(agent, left, right, trace, opensearch):
    def get(source, operation, argument=""):
        return agent.collect("checkout", source, left, right, argument, operation)["data"]

    if opensearch:
        assert get("opensearch", "log_fields")["trace_id"] == ["keyword"]
        assert get("opensearch", "log_count", "database timeout")["total"] == 1
        assert get("opensearch", "log_examples")["examples"][0]["fields"]["trace_id"] == trace
    assert "telemetry_lab_latency_seconds" in get("prometheus", "metric_names")["names"]
    series = get("prometheus", "metric_series", "telemetry_lab_latency_seconds")["series"]
    assert len(series) == 1 and series[0]["mean"] == 0.65
    assert get("loki", "log_count", "database timeout")["total"] == 1
    assert trace in get("loki", "log_examples", "database timeout")["examples"][0]["message"]
    points = get("zabbix", "history", "latency")["points"]
    assert points and float(points[0]["value"]) == 0.65
    assert get("zabbix", "events")["events"] and get("zabbix", "problems")["events"]
    assert any(item["id"] == trace for item in get("jaeger", "trace_search"))
    assert get("jaeger", "trace_by_id", trace)[0]["spans"][0]["duration"] == 650000
    assert not agent.collect("checkout", "jaeger", left - 86400, right - 86400, "", "trace_search")["data"]
    print("PASS Prometheus, Loki, Zabbix (reader token), Jaeger v3" +
          (", OpenSearch" if opensearch else ""), flush=True)


def verify_discovery(agent, name, left, right):
    scope = CORE["discovery_sources"](agent.config)

    def get(source, operation, **options):
        return agent.explore(scope, dict(source=source, operation=operation, **options), left, right)["data"]

    redis = name + "-redis"
    assert get("opensearch", "index_list", argument="redis")["indices"] == [redis]
    assert get("opensearch", "index_fields", index=redis)["types"]["instance"] == ["keyword"]
    logs = get("opensearch", "search_logs", index=redis, filters={"instance": "redis-prod-03"})
    assert logs["total"] == 1 and logs["examples"][0]["index"] == redis
    assert get("opensearch", "count_logs", index=name + "-*")["total"] == 3
    for rejected in ("unrelated-index", name + "-alias", "*"):
        try:
            get("opensearch", "count_logs", index=rejected)
        except CORE["ReadRejected"]:
            continue
        raise AssertionError("unsafe index accepted: " + rejected)
    series = get("prometheus", "metric_labels", argument="telemetry_lab_latency_seconds", filters={"service": "checkout"})
    assert series["labels"] and all(row["service"] == "checkout" for row in series["labels"])
    assert get("prometheus", "metric_series", argument="telemetry_lab_latency_seconds",
               filters={"service": "checkout"})["series"][0]["mean"] == 0.65
    streams = get("loki", "log_streams", filters={"service": "checkout"})["labels"]
    assert len(streams) == 1 and streams[0]["fixture"] == name and streams[0]["service"] == "checkout"
    try:
        get("loki", "log_streams", filters={"fixture": "other"})
    except CORE["ReadRejected"]:
        print("PASS discovery operations and scope enforcement", flush=True)
    else:
        raise AssertionError("scope label override accepted")


def run_agent(path, phase, args):
    prefix = [sys.executable, "-B", str(APP), "--config", str(path)]
    started = time.monotonic()
    result = subprocess.run(prefix + args, capture_output=True, text=True)
    path.with_name(phase + ".jsonl").write_text(result.stdout, encoding="utf-8")
    path.with_name(phase + ".stderr").write_text(result.stderr, encoding="utf-8")
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    record = rows[0] if rows else {}
    if phase == "online" and record.get("run_id"):
        audit = subprocess.check_output(prefix + ["show", record["run_id"], "--shadow"], text=True)
        path.with_name("online-run.json").write_text(audit, encoding="utf-8")
        record = json.loads(audit)
    operations = [q["operation"] for q in record.get("queries", [])
                  if q.get("status") == "ok" and q.get("operation")]
    print("{}: {:.1f}s, rc={}, status={}, evidence={}, operations={}, issues={}".format(
        phase, time.monotonic() - started, result.returncode, record.get("status"),
        len(record.get("evidence", {})), operations,
        record.get("issues", [])), flush=True)
    if result.returncode != 0 or record.get("status") != "complete":
        return False
    if phase == "manual" and not {"log_examples", "trace_search"}.issubset(operations):
        print("FAIL manual: expected successful Loki and Jaeger follow-up requests", flush=True)
        return False
    if phase == "discovery":
        evidence = record.get("evidence", {})
        redis = {ref for ref, item in evidence.items() if item.get("operation") == "search_logs"
                 and any(example["fields"].get("instance") == "redis-prod-03"
                         for example in item["data"]["examples"])}
        checked = {example["fields"].get("component") for item in evidence.values()
                   if item.get("operation") == "search_logs" for example in item["data"]["examples"]}
        if (not {"gateway", "orders-api", "redis"}.issubset(checked) or "index_list" not in operations
                or "api-5xx" not in record.get("skills", [])
                or not any(redis.intersection(event["references"]) for event in record["events"])):
            print("FAIL discovery: expected index discovery, Skill and linked Redis evidence", flush=True)
            return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-url", default="http://127.0.0.1:8080")
    parser.add_argument("--model", default="test")
    parser.add_argument("--reasoning-effort", choices=("none", "low", "medium", "high"))
    parser.add_argument("--skip-opensearch", action="store_true")
    parser.add_argument("--sources-only", action="store_true")
    parser.add_argument("--discovery", action="store_true", help="also test following a dependency across indices")
    args = parser.parse_args()
    if args.discovery and args.skip_opensearch:
        parser.error("--discovery requires OpenSearch")
    os.umask(0o077)
    if not args.sources_only:
        models = request(args.model_url.rstrip("/") + "/v1/models", token=os.environ["TELEMETRY_LAB_MODEL_TOKEN"])
        assert args.model in [item["id"] for item in models["data"]]
        print("PASS model discovery: " + args.model, flush=True)
    opensearch = not args.skip_opensearch
    for kind, route in (("prometheus", "/-/ready"), ("loki", "/ready"), ("jaeger", "/api/v3/services"),
                        ("opensearch", "/_cluster/health")):
        if kind != "opensearch" or opensearch:
            wait_for(kind, lambda: request(URLS[kind] + route))
    name = "lab-" + uuid.uuid4().hex[:10]
    trace = uuid.uuid4().hex
    host, item = seed_zabbix(name)

    def seed_zabbix_sample():
        instant = int(time.time()) - 2
        send_zabbix(name, instant)
        return instant

    instant = wait_for("Zabbix trapper", seed_zabbix_sample, seconds=125)
    seed(instant, name, trace, opensearch)
    end = instant + 10
    profile = {"metrics": {"latency": 'telemetry_lab_latency_seconds{service="checkout"}'},
               "prometheus_labels": {"service": "checkout"},
               "loki_labels": {"service": "checkout", "fixture": name},
               "zabbix": {"host_ids": [host], "items": {"latency": {"id": item, "type": 0}}},
               "trace_service": "checkout"}
    if opensearch:
        profile["logs"] = {"time_field": "@timestamp", "service_field": "service",
                           "group_field": "signature", "message_field": "message", "result_fields": ["trace_id"]}
    cfg = {"model": {"url": args.model_url, "name": args.model},
           "sources": {k: {"url": v} for k, v in URLS.items() if k != "opensearch" or opensearch},
           "services": {"checkout": profile},
           "limits": {"window": 60, "http_timeout": 100, "deadline": 300, "output_tokens": 6000}}
    if opensearch:
        cfg["sources"]["opensearch"]["search"] = {"index_patterns": [name],
            "result_fields": ["service", "signature", "trace_id"], "filter_fields": ["service"]}
    cfg["sources"]["loki"]["search"] = {"labels": {"fixture": name}, "filter_labels": ["service"]}
    cfg["sources"]["prometheus"]["search"] = {"labels": {"job": "telemetry-lab"}, "filter_labels": ["service"]}
    cfg["sources"]["jaeger"]["api"] = "v3"
    cfg["sources"]["zabbix"]["token_env"] = "TELEMETRY_LAB_ZABBIX_TOKEN"
    if args.discovery:
        seed_discovery(name, instant)
        cfg["skill_paths"] = [str(ROOT.parent / "skills" / "builtin")]
        cfg["sources"]["opensearch"]["search"] = {
            "index_patterns": [name, name + "-*"], "fixed_filters": {"environment": "prod"},
            "result_fields": ["component", "instance", "route"],
            "filter_fields": ["component", "inst*", "route"]}
        cfg["sources"]["prometheus"]["search"] = {
            "labels": {"job": "telemetry-lab"}, "filter_labels": ["service"]}
        cfg["sources"]["loki"]["search"] = {
            "labels": {"fixture": name}, "filter_labels": ["service"]}
        cfg["limits"]["requests"] = 10
    if not args.sources_only:
        cfg["model"]["token_env"] = "TELEMETRY_LAB_MODEL_TOKEN"
        if args.reasoning_effort:
            cfg["model"]["reasoning_effort"] = args.reasoning_effort
    folder = ROOT / ".runs" / name
    folder.mkdir(parents=True)
    path = folder / "config.yml"
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Artifacts:", folder, flush=True)
    agent = CORE["Agent"](CORE["configure"](path))
    wait_for("source assertions", lambda: verify(agent, instant - 50, end, trace, opensearch))
    if args.discovery:
        wait_for("discovery assertions", lambda: verify_discovery(agent, name, instant - 50, end))
    if args.sources_only:
        return 0
    while time.time() <= end:
        time.sleep(1)
    manual = run_agent(path, "manual", ["manual", "--at", CORE["iso"](instant),
                         "--question", "Почему выросла задержка checkout? Получи примеры логов через Loki "
                         "log_examples, найди сервис и проверь его через Jaeger trace_search. "
                         "В этой проверке выполни trace_search после обнаружения сервиса. "
                         "Сопоставь результат с метрикой."])
    online = run_agent(path, "online", ["online", "--service", "checkout", "--shadow",
                         "--once", "--end", CORE["iso"](end)])
    discovery = not args.discovery or run_agent(path, "discovery", ["manual", "--at", CORE["iso"](instant),
            "--question", "Почему шлюз начал возвращать 502 на /orders? Используй skill api-5xx. "
                          "Начни со списка индексов OpenSearch без фильтра по имени. Проверь отдельно "
                          "логи шлюза и каждое найденное следующее звено. Если узнаешь имя экземпляра, "
                          "проверь его собственный журнал по структурному полю instance. Укажи ссылки на основания."])
    return 0 if manual and online and discovery else 1


if __name__ == "__main__":
    sys.exit(main())
