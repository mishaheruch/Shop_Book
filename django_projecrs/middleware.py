import logging
from time import perf_counter


logger = logging.getLogger(__name__)


class RequestTimingMiddleware:
    """Log each request's method, path, response status, and elapsed time."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started_at = perf_counter()

        try:
            response = self.get_response(request)
        except Exception:
            elapsed_ms = (perf_counter() - started_at) * 1000
            logger.exception(
                "Request failed: %s %s after %.2f ms",
                request.method,
                request.path,
                elapsed_ms,
            )
            raise

        elapsed_ms = (perf_counter() - started_at) * 1000
        log = logger.error if response.status_code >= 500 else logger.info
        log(
            "HTTP %s %s returned %s in %.2f ms",
            request.method,
            request.path,
            response.status_code,
            elapsed_ms,
        )
        return response
