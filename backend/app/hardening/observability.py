from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response

HTTP_REQUESTS = Counter(
    "massmedia_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "massmedia_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
)
PUBLISH_JOBS = Counter(
    "massmedia_publish_jobs_total",
    "Publish job outcomes",
    ["outcome"],
)
QUEUE_DEPTH = Gauge("massmedia_publish_queue_depth", "Current pending publish jobs")


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def instrument_fastapi(app, *, enabled: bool = True) -> None:
    if not enabled:
        return

    @app.middleware("http")
    async def metrics_middleware(request, call_next):
        import time

        if request.url.path == "/metrics":
            return await call_next(request)
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        # Use the registered route template (for example /accounts/{id}), not
        # the raw URL, to avoid high-cardinality labels from IDs/query strings.
        path = getattr(route, "path", "/unmatched")
        HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, path).observe(time.perf_counter() - started)
        return response

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics():
        return metrics_response()
