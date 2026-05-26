from collections import defaultdict
from time import perf_counter
from typing import Awaitable, Callable
import uuid

from fastapi import Request, Response


class MetricsRegistry:
    def __init__(self) -> None:
        self.request_count: dict[str, int] = defaultdict(int)
        self.request_latency_total: dict[str, float] = defaultdict(float)

    def observe(self, method: str, path: str, status_code: int, latency_seconds: float) -> None:
        key = f'{method}_{path}_{status_code}'.replace("/", "_").replace("{", "").replace("}", "")
        self.request_count[key] += 1
        self.request_latency_total[key] += latency_seconds

    def render_prometheus(self) -> str:
        lines = [
            "# HELP rag_http_requests_total Total HTTP requests.",
            "# TYPE rag_http_requests_total counter",
        ]
        for key, value in sorted(self.request_count.items()):
            lines.append(f'rag_http_requests_total{{route="{key}"}} {value}')
        lines.extend(
            [
                "# HELP rag_http_request_latency_seconds_total Total HTTP request latency.",
                "# TYPE rag_http_request_latency_seconds_total counter",
            ]
        )
        for key, value in sorted(self.request_latency_total.items()):
            lines.append(f'rag_http_request_latency_seconds_total{{route="{key}"}} {value:.6f}')
        return "\n".join(lines) + "\n"


metrics = MetricsRegistry()


async def metrics_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
    request.state.request_id = request_id
    started = perf_counter()
    response = await call_next(request)
    elapsed = perf_counter() - started
    response.headers["x-request-id"] = request_id
    metrics.observe(request.method, request.url.path, response.status_code, elapsed)
    return response
