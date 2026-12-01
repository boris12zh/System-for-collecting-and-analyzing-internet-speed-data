"""speedtest-cli adapter that performs real measurements (US03.3).

``speedtest-cli`` is an optional dependency (``pip install -e ".[measurement]"``)
and is imported lazily, so the rest of the application works without it.
The client factory is injectable so tests never touch the network.
"""

import importlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from math import isfinite
from typing import Any

from speed_tracker.core.errors import SpeedTestError
from speed_tracker.core.interfaces import MetricCallback, ProgressCallback
from speed_tracker.core.models import SpeedTestResult

BITS_PER_MEGABIT = 1_000_000

logger = logging.getLogger(__name__)

# speedtest-cli records 3600 s for every failed latency probe, so a server that
# cannot be reached shows up as an enormous "ping" (all probes failed = 1,800,000 ms).
UNREACHABLE_LATENCY_MS = 600_000.0

NO_SERVER_MESSAGE = "No speedtest.net server answered. Try again in a few minutes."

ClientFactory = Callable[[], Any]


def make_client_factory(secure: bool) -> ClientFactory:
    """Create speedtest-cli clients over HTTPS (``secure``) or plain HTTP."""

    def factory() -> Any:
        try:
            speedtest = importlib.import_module("speedtest")
        except ImportError as exc:
            raise SpeedTestError(
                'speedtest-cli is not installed. Run: pip install -e ".[measurement]"'
            ) from exc
        return speedtest.Speedtest(secure=secure)

    return factory


_NO_CONNECTION_MARKERS = (
    "getaddrinfo",  # Windows: DNS lookup failed
    "errno 11001",
    "name or service not known",  # Linux
    "nodename nor servname",  # macOS
    "temporary failure in name resolution",
    "network is unreachable",
    "no route to host",
    "connection refused",
)


def describe_failure(exc: BaseException) -> str:
    """Turn library/network exceptions into a message a user can act on."""
    text = str(exc).strip()
    lowered = text.lower()
    if any(marker in lowered for marker in _NO_CONNECTION_MARKERS):
        return "No internet connection: speedtest.net could not be reached."
    if isinstance(exc, TimeoutError) or "timed out" in lowered:
        return "The speed test timed out because the connection is too slow or unstable."
    if type(exc).__name__ in ("ConfigRetrievalError", "ServersRetrievalError"):
        return "Could not get the server list from speedtest.net. The service may be down."
    if type(exc).__name__ == "SpeedtestBestServerFailure":
        return NO_SERVER_MESSAGE
    return f"Speed test failed: {text or type(exc).__name__}."


def _describe_server(server: Any) -> str | None:
    if not isinstance(server, dict):
        return None
    sponsor = str(server.get("sponsor", "")).strip()
    location = ", ".join(
        part for part in (str(server.get(key, "")).strip() for key in ("name", "country")) if part
    )
    text = " - ".join(part for part in (sponsor, location) if part)
    return text or None


class SpeedtestCliProvider:
    """Measure ping, download and upload against the nearest Speedtest.net server."""

    def __init__(self, *client_factories: ClientFactory) -> None:
        """Client factories are tried in order until one reaches a server.

        Default: HTTPS first, then plain HTTP, because some speedtest.net servers
        do not answer latency checks over HTTPS.
        """
        self._client_factories = client_factories or (
            make_client_factory(secure=True),
            make_client_factory(secure=False),
        )

    def _connect(self, report: ProgressCallback) -> tuple[Any, Any, float]:
        """Return (client, server, ping_ms) for the first connection that works."""
        last_error: Exception | None = None
        for attempt, factory in enumerate(self._client_factories):
            if attempt:
                report("Retrying with another connection type")
            try:
                client = factory()
                report("Selecting best server and measuring ping")
                server = client.get_best_server()
                ping_ms = float(client.results.ping)
            except SpeedTestError:
                raise
            except Exception as exc:  # try the next connection type
                logger.warning("Connection attempt failed (%s: %s)", type(exc).__name__, exc)
                last_error = exc
                continue
            if not ping_ms >= UNREACHABLE_LATENCY_MS:  # also lets NaN through to validation
                return client, server, ping_ms
            logger.warning("No server reachable on connection attempt %d", attempt + 1)
            last_error = None
        if last_error is not None:
            raise SpeedTestError(describe_failure(last_error)) from last_error
        raise SpeedTestError(NO_SERVER_MESSAGE)

    def run_test(
        self,
        on_progress: ProgressCallback | None = None,
        on_metric: MetricCallback | None = None,
    ) -> SpeedTestResult:
        def report(message: str) -> None:
            if on_progress is not None:
                on_progress(message)

        def publish(metric: str, value: float) -> None:
            if on_metric is not None and isfinite(value) and value >= 0:
                on_metric(metric, value)

        try:
            report("Connecting to speedtest.net")
            client, server, ping_ms = self._connect(report)
            publish("ping_ms", ping_ms)
            report("Measuring download speed")
            download_bps = float(client.download())
            publish("download_mbps", download_bps / BITS_PER_MEGABIT)
            report("Measuring upload speed")
            upload_bps = float(client.upload(pre_allocate=False))
            publish("upload_mbps", upload_bps / BITS_PER_MEGABIT)
        except SpeedTestError:
            raise
        except Exception as exc:  # Network/library failures of any kind end the test.
            logger.warning("Speed test failed (%s: %s)", type(exc).__name__, exc)
            raise SpeedTestError(describe_failure(exc)) from exc

        if download_bps <= 0 or upload_bps <= 0:
            raise SpeedTestError("Speed test failed: the server returned no measurement data.")
        try:
            result = SpeedTestResult(
                download_mbps=download_bps / BITS_PER_MEGABIT,
                upload_mbps=upload_bps / BITS_PER_MEGABIT,
                ping_ms=ping_ms,
                measured_at=datetime.now(UTC),
                server_name=_describe_server(server),
            )
        except ValueError as exc:
            raise SpeedTestError(f"Speed test returned invalid values: {exc}.") from exc
        report("Speed test complete")
        return result
