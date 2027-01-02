"""A small OpenTelemetry exporter: spans and metrics as OTLP/JSON.

No SDK and no dependencies. The suite runs in a container with nothing but
the compilers in it, and OTLP/JSON over HTTP is a documented, stable wire
format (opentelemetry-proto, "OTLP/HTTP JSON"), so it is written by hand.

Everything is kept in memory and written once at the end:
  * to files, as OTLP/JSON export requests (the format the collector's
    otlpjsonfile receiver reads), always;
  * to an OTLP/HTTP endpoint, when OTEL_EXPORTER_OTLP_ENDPOINT (or the
    _TRACES_/_METRICS_ variants) is set, honouring OTEL_EXPORTER_OTLP_HEADERS,
    OTEL_SERVICE_NAME and OTEL_RESOURCE_ATTRIBUTES.
"""

from __future__ import annotations

import json
import os
import platform
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

SCOPE = {"name": "cobench", "version": "0.1.0"}

# OTLP enums
SPAN_KIND_INTERNAL = 1
STATUS_UNSET, STATUS_OK, STATUS_ERROR = 0, 1, 2
AGGREGATION_TEMPORALITY_CUMULATIVE = 2

# Histogram buckets for durations in seconds: 1 ms to 10 minutes.
DURATION_BOUNDS = [0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5,
                   5, 10, 25, 50, 100, 250, 600]


def now_ns() -> int:
    return time.time_ns()


def _any_value(v):
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}  # int64 is a string in OTLP/JSON
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, (list, tuple)):
        return {"arrayValue": {"values": [_any_value(x) for x in v]}}
    return {"stringValue": str(v)}


def attributes(d: dict) -> list:
    return [{"key": k, "value": _any_value(v)} for k, v in d.items()
            if v is not None]


class Span:
    __slots__ = ("tracer", "name", "trace_id", "span_id", "parent_id",
                 "start", "end", "attrs", "events", "status", "message")

    def __init__(self, tracer, name, parent=None, start=None, attrs=None):
        self.tracer = tracer
        self.name = name
        self.trace_id = parent.trace_id if parent else tracer.trace_id
        self.span_id = secrets.token_hex(8)
        self.parent_id = parent.span_id if parent else ""
        self.start = start if start is not None else now_ns()
        self.end = None
        self.attrs = dict(attrs or {})
        self.events = []
        self.status = STATUS_UNSET
        self.message = ""

    def set(self, **attrs):
        self.attrs.update(attrs)
        return self

    def event(self, name, ts=None, **attrs):
        self.events.append((name, ts if ts is not None else now_ns(), attrs))

    def fail(self, message):
        self.status, self.message = STATUS_ERROR, message

    def finish(self, end=None):
        if self.end is None:
            self.end = end if end is not None else now_ns()
            if self.status == STATUS_UNSET:
                self.status = STATUS_OK
            self.tracer.finished.append(self)
        return self

    def child(self, name, start=None, **attrs):
        return Span(self.tracer, name, parent=self, start=start, attrs=attrs)

    # context-manager form for code paths in the harness itself
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc is not None:
            self.fail(f"{exc_type.__name__}: {exc}")
        self.finish()
        return False

    def to_otlp(self):
        s = {
            "traceId": self.trace_id,
            "spanId": self.span_id,
            "name": self.name,
            "kind": SPAN_KIND_INTERNAL,
            "startTimeUnixNano": str(self.start),
            "endTimeUnixNano": str(self.end),
            "attributes": attributes(self.attrs),
            "status": {"code": self.status},
        }
        if self.parent_id:
            s["parentSpanId"] = self.parent_id
        if self.message:
            s["status"]["message"] = self.message
        if self.events:
            s["events"] = [{"name": n, "timeUnixNano": str(t),
                            "attributes": attributes(a)}
                           for n, t, a in self.events]
        return s


class Histogram:
    """A cumulative explicit-bucket histogram, one point per attribute set."""

    def __init__(self, name, unit, description, bounds=DURATION_BOUNDS):
        self.name, self.unit, self.description = name, unit, description
        self.bounds = bounds
        self.points = {}  # frozen attrs -> [count, sum, min, max, buckets]

    def record(self, value, **attrs):
        key = tuple(sorted(attrs.items()))
        p = self.points.get(key)
        if p is None:
            p = self.points[key] = [0, 0.0, value, value,
                                    [0] * (len(self.bounds) + 1)]
        p[0] += 1
        p[1] += value
        p[2] = min(p[2], value)
        p[3] = max(p[3], value)
        i = 0
        while i < len(self.bounds) and value > self.bounds[i]:
            i += 1
        p[4][i] += 1

    def to_otlp(self, start, end):
        pts = []
        for key, (count, total, lo, hi, buckets) in self.points.items():
            pts.append({
                "attributes": attributes(dict(key)),
                "startTimeUnixNano": str(start),
                "timeUnixNano": str(end),
                "count": str(count),
                "sum": total,
                "min": lo,
                "max": hi,
                "bucketCounts": [str(b) for b in buckets],
                "explicitBounds": self.bounds,
            })
        return {"name": self.name, "unit": self.unit,
                "description": self.description,
                "histogram": {"dataPoints": pts,
                              "aggregationTemporality":
                                  AGGREGATION_TEMPORALITY_CUMULATIVE}}


class Gauge:
    def __init__(self, name, unit, description):
        self.name, self.unit, self.description = name, unit, description
        self.points = []

    def record(self, value, **attrs):
        self.points.append((now_ns(), value, attrs))

    def to_otlp(self, start, end):
        pts = []
        for ts, value, attrs in self.points:
            p = {"attributes": attributes(attrs), "timeUnixNano": str(ts)}
            if isinstance(value, int):
                p["asInt"] = str(value)
            else:
                p["asDouble"] = value
            pts.append(p)
        return {"name": self.name, "unit": self.unit,
                "description": self.description, "gauge": {"dataPoints": pts}}


def _resource_from_env(extra: dict) -> dict:
    res = {
        "service.name": os.environ.get("OTEL_SERVICE_NAME", "cobench"),
        "service.version": SCOPE["version"],
        "host.name": platform.node(),
        "host.arch": platform.machine(),
        "os.type": platform.system().lower(),
        "os.description": platform.platform(),
        "process.runtime.name": platform.python_implementation(),
        "process.runtime.version": platform.python_version(),
    }
    res.update(extra)
    for pair in os.environ.get("OTEL_RESOURCE_ATTRIBUTES", "").split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            res[k.strip()] = urllib.parse.unquote(v.strip())
    return res


class Telemetry:
    """One trace (the whole suite run) plus its metrics."""

    def __init__(self, resource: dict | None = None):
        self.trace_id = secrets.token_hex(16)
        self.finished: list[Span] = []
        self.resource = _resource_from_env(resource or {})
        self.started = now_ns()
        self.metrics = {}

    def span(self, name, parent=None, start=None, **attrs):
        return Span(self, name, parent=parent, start=start, attrs=attrs)

    def histogram(self, name, unit, description):
        return self.metrics.setdefault(name, Histogram(name, unit, description))

    def gauge(self, name, unit, description):
        return self.metrics.setdefault(name, Gauge(name, unit, description))

    # ---- export ------------------------------------------------------
    def traces_request(self):
        return {"resourceSpans": [{
            "resource": {"attributes": attributes(self.resource)},
            "scopeSpans": [{"scope": SCOPE,
                            "spans": [s.to_otlp() for s in self.finished]}],
        }]}

    def trace_batches(self, limit=128, projection=False):
        """Preserve every trace/span/parent ID across request boundaries.

        The explicit cobcollect mode transmits its documented private trace
        projection only; the complete local OTLP files remain authoritative.
        """
        if not 1 <= limit <= 128:
            raise ValueError("trace batch limit must be 1..128")
        source = self.traces_request()["resourceSpans"][0]
        resource = source["resource"]
        spans = source["scopeSpans"][0]["spans"]
        scope = source["scopeSpans"][0]["scope"]
        if projection:
            resource = {"attributes": [a for a in resource["attributes"]
                                       if a["key"] == "service.name"]}
            fields = {"traceId", "spanId", "parentSpanId", "name", "kind",
                      "startTimeUnixNano", "endTimeUnixNano", "status"}
            spans = [{k: ({"code": v["code"]} if k == "status" else v)
                      for k, v in s.items() if k in fields} for s in spans]
        return [{"resourceSpans": [{"resource": resource,
                 "scopeSpans": [{"scope": scope, "spans": spans[i:i + limit]}]}]}
                for i in range(0, len(spans), limit)]

    def metrics_request(self):
        end = now_ns()
        return {"resourceMetrics": [{
            "resource": {"attributes": attributes(self.resource)},
            "scopeMetrics": [{"scope": SCOPE,
                              "metrics": [m.to_otlp(self.started, end)
                                          for m in self.metrics.values()]}],
        }]}

    def write_files(self, directory):
        os.makedirs(directory, exist_ok=True)
        paths = {}
        for kind, body in (("traces", self.traces_request()),
                           ("metrics", self.metrics_request())):
            path = os.path.join(directory, f"{kind}.json")
            with open(path, "w") as f:
                # one export request per line: the otlpjsonfile format
                f.write(json.dumps(body, separators=(",", ":")) + "\n")
            paths[kind] = path
        return paths

    def export_http(self, log=print):
        """POST to the configured OTLP/HTTP endpoint, if any.

        Returns a list of (signal, batch number, outcome) for the report."""
        base = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").rstrip("/")
        targets = {
            "traces": os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
            or (base and base + "/v1/traces"),
            "metrics": os.environ.get("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT")
            or (base and base + "/v1/metrics"),
        }
        headers = {"Content-Type": "application/json"}
        for pair in os.environ.get("OTEL_EXPORTER_OTLP_HEADERS", "").split(","):
            if "=" in pair:
                k, v = pair.split("=", 1)
                headers[k.strip()] = urllib.parse.unquote(v.strip())
        mode = os.environ.get("COBENCH_OTEL_MODE", "otlp")
        if mode not in ("otlp", "cobcollect"):
            raise ValueError("COBENCH_OTEL_MODE must be otlp or cobcollect")
        results = []
        for signal, url in targets.items():
            if not url:
                continue
            if mode == "cobcollect" and signal == "metrics":
                log("otel: metrics retained locally; Cobcollect is trace-only")
                continue
            bodies = (self.trace_batches(projection=True)
                      if mode == "cobcollect" else
                      [self.traces_request() if signal == "traces" else self.metrics_request()])
            for idx, body in enumerate(bodies, 1):
                data = json.dumps(body, separators=(",", ":")).encode()
                if mode == "cobcollect" and len(data) > 1048576:
                    outcome = "failed: projected batch exceeds receiver limit"
                else:
                    req = urllib.request.Request(url, data=data, headers=headers,
                                                 method="POST")
                    try:
                        with urllib.request.urlopen(req, timeout=30) as r:
                            reply = r.read(65537)
                            if len(reply) > 65536:
                                outcome = "failed: oversized response"
                            elif mode == "cobcollect":
                                response = json.loads(reply)
                                if not isinstance(response, dict):
                                    raise ValueError("invalid collector acknowledgement")
                                partial = response.get("partialSuccess", {})
                                if not isinstance(partial, dict):
                                    raise ValueError("invalid partialSuccess")
                                rejected = int(partial.get("rejectedSpans", 0))
                                if rejected < 0 or rejected > len(body["resourceSpans"][0]["scopeSpans"][0]["spans"]):
                                    raise ValueError("invalid rejectedSpans")
                                outcome = (f"partial: {rejected} rejected" if rejected or partial.get("errorMessage")
                                           else f"HTTP {r.status}")
                            else:
                                outcome = f"HTTP {r.status}"
                    except urllib.error.HTTPError as e:
                        outcome = f"HTTP {e.code}"
                    except (OSError, ValueError) as e:
                        outcome = f"failed: {type(e).__name__}"
                log(f"otel: {signal} batch {idx}/{len(bodies)}: {outcome}")
                results.append((signal, idx, outcome))
        return results
