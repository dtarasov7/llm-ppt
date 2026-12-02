#!/usr/bin/env python3
"""Check diagnostic API contracts without running the underlying products."""

import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError


ROOT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(ROOT / "telemetry-agent.py"))
KINDS = CORE["PROBES"]
START, END = 1796090340, 1796090460


class Response(io.BytesIO):
    def __init__(self, value, status=200):
        super().__init__(value)
        self.status = status


class Opener:
    def __init__(self):
        self.answer = {}
        self.status = 200
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        if self.status is None:
            raise URLError("sensitive local cause")
        body = self.answer if isinstance(self.answer, bytes) else json.dumps(self.answer).encode()
        if self.status >= 300:
            raise HTTPError(request.full_url, self.status, "test", {}, io.BytesIO(body))
        return Response(body, self.status)


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.secrets = patch.dict(os.environ, {"CONSUL_TEST_TOKEN": "sample-test-consul-token",
                                               "VAULT_TEST_TOKEN": "sample-test-vault-token",
                                               "MINIO_TEST_TOKEN": "sample-test-minio-token"})
        self.secrets.start()
        self.addCleanup(self.secrets.stop)
        self.sources = {name: {"type": name, "url": "http://localhost/" + name, "telemetry": False} for name in KINDS}
        self.sources["consul"]["token_env"] = "CONSUL_TEST_TOKEN"
        self.sources["vault"]["token_env"] = "VAULT_TEST_TOKEN"
        self.sources["minio"]["token_env"] = "MINIO_TEST_TOKEN"
        self.sources["jaeger"]["api"] = "v3"
        self.targets = {name: {"source": name} for name in KINDS}
        self.targets["opensearch"]["indices"] = ["logs-a"]
        self.targets["prometheus"]["scrape_pools"] = ["api"]
        self.targets["consul"]["services"] = ["api"]
        self.targets["opensearch_dashboards"]["dashboards"] = ["orders"]
        self.targets["grafana"].update(dashboards=["orders"], datasources=["prom"])
        self.targets["jaeger"]["services"] = ["api"]
        self.targets["kafka"].update(cluster_id="cluster-1", topics=["orders"], groups=["workers"])
        self.targets["vmselect"].update(tenant="42:7", probe_metrics=["up"])
        self.targets["ipvs"]["metric_labels"] = {"local_address": "192.0.2.1"}
        self.targets["alertmanager"]["alert_names"] = ["DiskFull"]
        oss = {kind: [dict({k: v for k, v in self.sources[kind].items()
                            if k not in ("type", "telemetry")}, name=kind,
                          **{k: v for k, v in self.targets[kind].items() if k != "source"})]
               for kind in KINDS}
        raw = {"model": {"name": "fixture", "url": "http://localhost"}, "oss": oss,
               "limits": {"series": 2}}
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=str(ROOT)) as file:
            json.dump(raw, file)
            file.flush()
            self.agent = CORE["Agent"](CORE["configure"](Path(file.name)))
        self.targets = {kind: self.agent.config["oss_targets"][kind + "." + kind] for kind in KINDS}
        self.opener = Opener()
        for endpoint in self.agent.config["sources"].values():
            self.agent.openers[id(endpoint)] = self.opener

    def get(self, kind, operation, answer, argument="", status=200):
        self.opener.status, self.opener.answer = status, answer
        result = self.agent.diagnose(self.targets, kind, operation, argument, START, END)
        self.assertEqual(self.opener.requests[-1].get_method(), "GET")
        return result["data"]

    def test_search_cluster_and_index(self):
        for name in ("elasticsearch", "opensearch"):
            data = self.get(name, "cluster_health", {"status": "yellow", "ignored": "not returned"})
            self.assertEqual(data["result"], {"status": "yellow"})
        rows = [{"index": "logs-a", "state": "STARTED"}, {"index": "logs-b", "state": "STARTED"}]
        self.assertEqual(self.get("opensearch", "shards", rows, "logs-a")["total"], 1)
        self.assertIn("/_cat/shards/logs-a?", self.opener.requests[-1].full_url)

    def test_dashboards_and_grafana(self):
        body = {"status": {"overall": {"state": "red"}, "statuses": [{"id": "core", "state": "red"}]}}
        self.assertEqual(self.get("opensearch_dashboards", "components", body)["result"][0]["state"], "red")
        body = {"id": "orders", "type": "dashboard", "attributes": {"title": "Orders", "secret": "hidden"}}
        self.assertEqual(self.get("opensearch_dashboards", "dashboard", body, "orders")["result"]["id"], "orders")
        body = {"dashboard": {"uid": "orders", "panels": [{"id": 2, "datasource": {"uid": "prom"},
                                                          "targets": [{"expr": "private"}]}]}}
        data = self.get("grafana", "dashboard", body, "orders")
        self.assertEqual(data["result"]["dashboard.panels"]["rows"], [{"id": 2, "datasource.uid": "prom"}])
        data = self.get("grafana", "datasource_health", {"status": "ERROR", "message": "private"}, "prom", 400)
        self.assertEqual(data, {"http_status": 400, "result": {"status": "ERROR"}})

    def test_prometheus_and_jaeger(self):
        self.assertEqual(self.get("prometheus", "ready", b"not ready", status=503), {"http_status": 503})
        body = {"data": {"activeTargets": [{"scrapePool": "api", "health": "down", "lastError": "timeout"},
                                           {"scrapePool": "other", "health": "up"}]}}
        data = self.get("prometheus", "scrape_targets", body, "api")
        self.assertEqual(data["result"], [{"scrapePool": "api", "health": "down", "lastError": "timeout"}])
        body = {"data": {"groups": [{"name": "api", "rules": [{"name": "foo", "health": "err", "query": "private"}]}]}}
        data = self.get("prometheus", "rule_groups", body)
        self.assertEqual(data["result"][0]["rules"]["rows"], [{"name": "foo", "health": "err"}])
        self.assertEqual(self.get("jaeger", "query_services", {"services": ["api"]})["result"], ["api"])
        self.agent.config["sources"][self.targets["jaeger"]["source"]]["api"] = "legacy"
        self.assertEqual(self.get("jaeger", "query_services", {"data": ["legacy"]})["result"], ["legacy"])
        self.assertTrue(self.opener.requests[-1].full_url.endswith("/api/services"))

    def test_consul_and_vault_unhealthy_with_diagnostic_fields(self):
        self.assertEqual(self.get("consul", "leader", "")["result"], "")
        body = {"Healthy": False, "FailureTolerance": 0, "Servers": [{"Name": "n1", "Healthy": False}]}
        data = self.get("consul", "autopilot", body, status=429)
        self.assertEqual(data["result"]["Healthy"], False)
        self.assertEqual(self.opener.requests[-1].get_header("X-consul-token"), "sample-test-consul-token")
        body = {"initialized": True, "sealed": True, "root_token": "secret payload"}
        self.assertEqual(self.get("vault", "health", body, status=503),
                         {"http_status": 503, "result": {"initialized": True, "sealed": True}})
        self.assertEqual(self.opener.requests[-1].get_header("X-vault-token"), "sample-test-vault-token")
        self.assertEqual(self.get("vault", "ha_status", body, status=403), {"http_status": 403})
        for key in ("nodes", "Nodes"):
            body = {key: [{"hostname": "vault-a", "active_node": True, "api_address": "hidden"}]}
            self.assertEqual(self.get("vault", "ha_status", body)["result"],
                             [{"hostname": "vault-a", "active_node": True}])

    def test_kafka_scope_sort_and_paging(self):
        body = {"metadata": {"next": "https://unconfigured.invalid/"},
                "data": [{"topic_name": "other", "lag": 90}, {"topic_name": "orders", "lag": 5},
                         {"topic_name": "orders", "lag": 9}, {"topic_name": "orders", "lag": 7}]}
        data = self.get("kafka", "group_lag", body, "workers")
        self.assertEqual([row["lag"] for row in data["result"]], [9, 7])
        self.assertTrue(data["truncated"])
        self.assertEqual(len(self.opener.requests), 1)
        self.assertTrue(self.opener.requests[-1].full_url.endswith("/v3/clusters/cluster-1/consumer-groups/workers/lags"))

    def test_rejects_names_before_contacting_the_endpoint(self):
        for name, operation, argument in (("missing", "health", ""), ("vault", "secret", ""),
                                          ("kafka", "group_lag", "another"), ("opensearch", "shards", "*"),
                                          ("grafana", "health", "/arbitrary")):
            with self.assertRaises(CORE["ReadRejected"]):
                self.agent.diagnose(self.targets, name, operation, argument, START, END)
        self.assertEqual(self.opener.requests, [])

    def test_oversized_response_preserves_http_status(self):
        self.agent.limits["response_bytes"] = 16
        for status in (200, 503):
            data = self.get("vault", "health", b"x" * 32, status=status)
            self.assertEqual(data["http_status"], status)
            self.assertEqual(data["error"], "response exceeds byte limit")

    def test_victoriametrics_strict_query_and_metric_sampling(self):
        body = {"status": "success", "isPartial": False, "data": {"resultType": "vector", "result": ["private"]}}
        result = self.get("vmselect", "query_check", body, "up")["result"]
        self.assertEqual(result, {"status": "success", "isPartial": False, "data.resultType": "vector", "series_count": 1})
        self.assertIn("/select/42:7/prometheus/api/v1/query?", self.opener.requests[-1].full_url)
        self.assertIn("deny_partial_response=1", self.opener.requests[-1].full_url)
        with self.assertRaises(CORE["ReadRejected"]):
            self.agent.diagnose(self.targets, "vmselect", "query_check", "sum(up)", START, END)
        raw = b'vm_rows_inserted_total{type="x"} 3\nvm_rows_inserted_total{type="y"} 4\nvm_rpc_rows_pending{addr="n1"} 10\n'
        data = self.get("vminsert", "ingestion_metrics", raw)
        self.assertEqual([row["metric"] for row in data["result"]], ["vm_rows_inserted_total", "vm_rpc_rows_pending"])
        self.assertTrue(data["truncated"])

    def test_minio_and_ceph_rgw_probes(self):
        body = b"<Error><Code>AccessDenied</Code><Message>private</Message><RequestId>Q1</RequestId></Error>"
        for kind in ("minio", "ceph_rgw"):
            self.assertEqual(self.get(kind, "s3_probe", body, status=403),
                             {"http_status": 403, "result": {"Code": "AccessDenied", "RequestId": "Q1"}})
            self.assertIsNone(self.opener.requests[-1].get_header("Authorization"))
        self.assertEqual(self.get("minio", "write_quorum", b"", status=503), {"http_status": 503})
        self.get("minio", "api_metrics", b"minio_api_requests_5xx_errors_total 1\n")
        self.assertEqual(self.opener.requests[-1].get_header("Authorization"), "Bearer sample-test-minio-token")
        metrics = b'ceph_health_status 1\nceph_kv_entry{private="config"} 1\n'
        self.assertEqual(self.get("ceph_exporter", "rados_metrics", metrics)["total"], 1)

    def test_balancer_and_ipvs_metrics(self):
        raw = (b"Active connections: 3\nserver accepts handled requests\n 4 4 9 \n"
               b"Reading: 0 Writing: 1 Waiting: 2 \n")
        self.assertEqual(self.get("nginx", "connections", raw)["result"]["waiting"], 2)
        raw = b'haproxy_server_status{proxy="s3",server="n1",state="DOWN"} 1\nhaproxy_server_status{state="UP"} 0\n'
        self.assertEqual(self.get("haproxy", "backend_metrics", raw)["result"][0]["labels"]["state"], "DOWN")
        raw = (b'node_ipvs_backend_weight{local_address="192.0.2.1",proto="TCP",untested="private"} 1\n'
               b'node_ipvs_backend_weight{local_address="192.0.2.2"} 2\n')
        self.assertEqual(self.get("ipvs", "backends", raw)["result"],
                         [{"metric": "node_ipvs_backend_weight", "value": 1, "labels": {"local_address": "192.0.2.1", "proto": "TCP"}}])
        self.assertEqual(self.get("keepalived", "vrrp_metrics", b"keepalived_up 1\n")["total"], 1)

    def test_alertmanager_projects_status_and_filters_alerts(self):
        body = {"cluster": {"status": "ready"}, "config": {"original": "private"}}
        self.assertEqual(self.get("alertmanager", "status", body)["result"], {"cluster.status": "ready"})
        rows = [{"labels": {"alertname": "DiskFull"}, "status": {"state": "suppressed", "silencedBy": ["s1"]},
                 "annotations": {"note": "hidden"}}, {"labels": {"alertname": "Other"}}]
        result = self.get("alertmanager", "alerts", rows, "DiskFull")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["result"][0]["status.silencedBy"]["rows"], ["s1"])

    def test_model_loop_keeps_network_failure_as_evidence_and_reuses_it(self):
        request = {"diagnose": {"target": "opensearch.opensearch", "operation": "cluster_health"}}
        event = {"signal": "", "summary": "failed", "impact": "", "cause": "", "confidence": "low",
                 "severity": "warning", "hypotheses": [], "references": ["E1"], "missing": "logs",
                 "mitigation": "", "prevention": ""}
        responses = iter((request, request, {"events": [event]}))
        self.agent.request_model = lambda context: next(responses)
        self.opener.status = None
        run = self.agent.investigate(None, START, END, "manual")
        self.assertEqual(run["status"], "complete")
        self.assertEqual(run["evidence"]["E1"]["data"], {"http_status": None, "error": "connection failed or timed out"})
        self.assertEqual(run["queries"][-1]["status"], "reused")
        self.assertEqual(len(self.opener.requests), 1)


if __name__ == "__main__":
    unittest.main()
