import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cobench import compare, guards, http_profile, lab, perf, runner
from cobench.otel import Telemetry


class PerfTests(unittest.TestCase):
    def test_parse_partial(self):
        data = perf.parse_stat("1234;;cycles;1000;100\n<not counted>;;instructions;0;0\n"
                               "5;;context-switches;100;100\n")
        self.assertEqual(data["cycles"], 1234)
        self.assertEqual(data["context-switches"], 5)
        self.assertIsNone(data["instructions"])
        self.assertIsNone(data["cache-misses"])

    def test_unavailable(self):
        with patch("cobench.perf.shutil.which", return_value=None):
            self.assertEqual(perf.measure([], None, {}, 1, None)["status"], "unavailable")


class TraceTests(unittest.TestCase):
    def test_large_trace_matches_projection(self):
        telemetry = Telemetry({"host.custom": "private"})
        root = telemetry.span("root", secret="private")
        for i in range(1127):
            root.child("child", value=i, hidden="private").finish()
        root.finish()
        batches = telemetry.trace_batches(projection=True)
        self.assertEqual(len(batches), 9)
        self.assertTrue(all(len(b["resourceSpans"][0]["scopeSpans"][0]["spans"]) <= 128
                            for b in batches))
        spans = [s for b in batches for s in b["resourceSpans"][0]["scopeSpans"][0]["spans"]]
        self.assertEqual(len(spans), 1128)
        self.assertEqual(len({s["spanId"] for s in spans}), 1128)
        self.assertTrue(all(s.get("parentSpanId") == root.span_id for s in spans[:-1]))
        self.assertTrue(all("attributes" not in s for s in spans))
        self.assertNotIn("private", json.dumps(batches))
        self.assertIn("private", json.dumps(telemetry.traces_request()))

    def test_trace_export_stays_local_for_metrics(self):
        t = Telemetry()
        for _ in range(129):
            t.span("test").finish()
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n): return b'{"partialSuccess":{"rejectedSpans":"1"}}'
        with patch.dict(os.environ, {"COBENCH_OTEL_MODE":"cobcollect",
                                      "OTEL_EXPORTER_OTLP_ENDPOINT":"http://127.0.0.1:4318"}, clear=True):
            with patch("urllib.request.urlopen", return_value=Response()) as u:
                result = t.export_http(log=lambda _: None)
        self.assertEqual(len(result), 2)
        self.assertEqual(u.call_count, 2)
        self.assertTrue(all(call.args[0].full_url.endswith("/v1/traces") for call in u.call_args_list))
        self.assertTrue(all(row[2] == "partial: 1 rejected" for row in result))


class ComparisonTests(unittest.TestCase):
    def sample(self, cmd, cwd, env, timeout):
        return {"exit": 0, "timeout": False, "lines": [(1, "42")],
                "wall": 2.0 if cmd[0] == "base" else 1.0,
                "user": 1, "sys": 0, "maxrss_kb": 10}

    def test_interleaved_pair(self):
        commands = {"baseline": (["base"], None, {}), "candidate": (["new"], None, {})}
        with patch("cobench.runner.run_once", side_effect=self.sample):
            r = compare.compare_pair("test", commands, ["42"], 10, 1, 123, 1)
        self.assertEqual(r["median_speedup"], 2)
        self.assertEqual(len(r["samples"]), 10)
        self.assertEqual({tuple(s["order"]) for s in r["samples"]},
                         {("candidate", "baseline"), ("baseline", "candidate")})

    def test_wrong_late_sample_fails(self):
        commands = {"baseline": (["base"], None, {}), "candidate": (["new"], None, {})}
        n = 0
        def bad(cmd, cwd, env, timeout):
            nonlocal n
            n += 1
            result = self.sample(cmd, cwd, env, timeout)
            if n == 5:
                result["lines"] = [(1, "43")]
            return result
        with patch("cobench.runner.run_once", side_effect=bad):
            r = compare.compare_pair("test", commands, ["42"], 4, 0, 123, 1)
        self.assertEqual(r["verdict"], "wrong")
        self.assertNotIn("median_speedup", r)

    def test_full_pin_required(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                lab.pinned_checkout("unused", "main", Path(d) / "repo", 1)

    def test_guard_rejects_new_fuzz_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            generator = path / "generator"
            generator.write_bytes(b"fake")
            with patch("subprocess.check_output", return_value=b"COBOL"), patch(
                    "cobench.guards.output", side_effect=[["42"], ["42"], ["43"]]):
                r = guards.fuzz(generator, "cobasm", {}, {"baseline": path, "candidate": path},
                                path / "cases", 1, 1, 2)
            self.assertEqual(r["status"], "failed")
            self.assertEqual(r["results"][0]["verdict"], "regression")


class HttpTests(unittest.TestCase):
    def test_response_mix(self):
        d = {"status": {"2xx": 75, "4xx": 25, "5xx": 0},
             "elapsed_sec": 1, "errors": {"read": 0}}
        self.assertTrue(http_profile.valid_load(d))
        d["status"]["5xx"] = 1
        self.assertFalse(http_profile.valid_load(d))
        d["status"]["5xx"] = 0
        d["errors"]["read"] = 1
        self.assertFalse(http_profile.valid_load(d))
        d["errors"]["read"] = 0
        d["status"]["4xx"] = 0
        self.assertFalse(http_profile.valid_load(d))

    def test_port_preflight_rejects_live_listener_but_accepts_time_wait(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError, f"port {port} is not available"):
                http_profile.check_port_available(port)
            # The server initiates a graceful close, leaving its local port
            # in TIME_WAIT. All application sockets are closed before retry.
            with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(2)
                    conn.shutdown(socket.SHUT_WR)
                    self.assertEqual(client.recv(1), b"")
                    client.shutdown(socket.SHUT_WR)
                    self.assertEqual(conn.recv(1), b"")
        # Reproduce the original false rejection, then prove the new check works.
        with socket.socket() as old:
            with self.assertRaises(OSError):
                old.bind(("0.0.0.0", port))
        http_profile.check_port_available(port)

    def test_http_flags_do_not_mutate_batch(self):
        spec = runner.load_compilers()["gnucobol"]
        self.assertIn("-fstatic-call", http_profile.http_spec("gnucobol", spec)["build"][0])
        self.assertNotIn("-fstatic-call", spec["build"][0])


if __name__ == "__main__":
    unittest.main()
