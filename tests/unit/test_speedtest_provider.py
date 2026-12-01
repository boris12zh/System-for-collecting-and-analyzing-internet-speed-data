"""speedtest-cli adapter, driven by a fake client (no network)."""

import sys
from types import SimpleNamespace
from typing import Any

import pytest

from speed_tracker.core.errors import SpeedTestError
from speed_tracker.infrastructure.speedtest_provider import SpeedtestCliProvider

SERVER = {"sponsor": "Vivacom", "name": "Sofia", "country": "Bulgaria"}


class FakeClient:
    def __init__(
        self,
        download: float = 95_500_000.0,
        upload: float = 38_200_000.0,
        ping: float = 12.8,
        server: Any = SERVER,
        fail_on: str | None = None,
    ) -> None:
        self._download = download
        self._upload = upload
        self._server = server
        self._fail_on = fail_on
        self.results = SimpleNamespace(ping=ping)
        self.upload_kwargs: dict[str, Any] = {}

    def _maybe_fail(self, step: str) -> None:
        if self._fail_on == step:
            raise OSError(f"{step} connection reset")

    def get_best_server(self) -> Any:
        self._maybe_fail("server")
        return self._server

    def download(self) -> float:
        self._maybe_fail("download")
        return self._download

    def upload(self, **kwargs: Any) -> float:
        self._maybe_fail("upload")
        self.upload_kwargs = kwargs
        return self._upload


def test_converts_bits_to_megabits_and_reports_progress() -> None:
    client = FakeClient()
    messages: list[str] = []
    result = SpeedtestCliProvider(lambda: client).run_test(messages.append)

    assert result.download_mbps == pytest.approx(95.5)
    assert result.upload_mbps == pytest.approx(38.2)
    assert result.ping_ms == 12.8
    assert result.server_name == "Vivacom - Sofia, Bulgaria"
    assert result.id is None
    assert result.measured_at.tzinfo is not None
    assert client.upload_kwargs == {"pre_allocate": False}
    assert messages[0] == "Connecting to speedtest.net"
    assert messages[-1] == "Speed test complete"
    assert "Measuring download speed" in messages


@pytest.mark.parametrize(
    ("server", "expected"),
    [
        ({"sponsor": "ISP"}, "ISP"),
        ({"name": "Plovdiv", "country": "Bulgaria"}, "Plovdiv, Bulgaria"),
        ({}, None),
        (None, None),
    ],
)
def test_server_description_is_defensive(server: Any, expected: str | None) -> None:
    result = SpeedtestCliProvider(lambda: FakeClient(server=server)).run_test()
    assert result.server_name == expected


@pytest.mark.parametrize("step", ["server", "download", "upload"])
def test_library_errors_become_speed_test_errors(step: str) -> None:
    provider = SpeedtestCliProvider(lambda: FakeClient(fail_on=step))
    with pytest.raises(SpeedTestError, match=f"{step} connection reset"):
        provider.run_test()


def test_client_construction_failure_is_wrapped() -> None:
    def factory() -> Any:
        raise RuntimeError("config retrieval failed")

    with pytest.raises(SpeedTestError, match="config retrieval failed"):
        SpeedtestCliProvider(factory).run_test()


def test_zero_throughput_is_an_error() -> None:
    provider = SpeedtestCliProvider(lambda: FakeClient(download=0.0))
    with pytest.raises(SpeedTestError, match="no measurement data"):
        provider.run_test()


def test_invalid_ping_is_an_error() -> None:
    provider = SpeedtestCliProvider(lambda: FakeClient(ping=float("nan")))
    with pytest.raises(SpeedTestError, match="invalid values"):
        provider.run_test()


def test_missing_library_gives_install_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    # A None entry in sys.modules makes any import of that name raise ImportError.
    monkeypatch.setitem(sys.modules, "speedtest", None)
    with pytest.raises(SpeedTestError, match="not installed"):
        SpeedtestCliProvider().run_test()


def test_metrics_are_published_as_soon_as_measured() -> None:
    events: list[tuple[str, float]] = []
    SpeedtestCliProvider(lambda: FakeClient()).run_test(
        on_metric=lambda m, v: events.append((m, v))
    )
    assert [name for name, _ in events] == ["ping_ms", "download_mbps", "upload_mbps"]
    assert events[0][1] == 12.8
    assert events[1][1] == pytest.approx(95.5)


def test_invalid_live_metric_is_not_published() -> None:
    events: list[tuple[str, float]] = []
    provider = SpeedtestCliProvider(lambda: FakeClient(ping=float("nan")))
    with pytest.raises(SpeedTestError):
        provider.run_test(on_metric=lambda m, v: events.append((m, v)))
    assert "ping_ms" not in [name for name, _ in events]


class ConfigRetrievalError(Exception):
    """Same class name as the speedtest-cli exception."""


class SpeedtestBestServerFailure(Exception):
    """Same class name as the speedtest-cli exception."""


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (OSError("<urlopen error [Errno 11001] getaddrinfo failed>"), "No internet connection"),
        (OSError("[Errno -2] Name or service not known"), "No internet connection"),
        (OSError("[Errno 101] Network is unreachable"), "No internet connection"),
        (TimeoutError("timed out"), "timed out"),
        (OSError("The read operation timed out"), "timed out"),
        (ConfigRetrievalError("HTTP Error 503"), "server list"),
        (SpeedtestBestServerFailure("Unable to connect to servers"), "No speedtest.net server"),
        (RuntimeError("something odd"), "Speed test failed: something odd."),
        (RuntimeError(), "Speed test failed: RuntimeError."),
    ],
)
def test_failures_get_user_friendly_messages(error: Exception, expected: str) -> None:
    def factory() -> Any:
        raise error

    with pytest.raises(SpeedTestError) as info:
        SpeedtestCliProvider(factory).run_test()
    assert expected in str(info.value)
    assert "Errno" not in str(info.value)


def test_unreachable_servers_fall_back_to_next_connection() -> None:
    messages: list[str] = []
    events: list[tuple[str, float]] = []
    provider = SpeedtestCliProvider(
        lambda: FakeClient(ping=1_800_000.0),  # HTTPS: every latency probe failed
        lambda: FakeClient(ping=21.0),  # HTTP works
    )
    result = provider.run_test(messages.append, lambda m, v: events.append((m, v)))
    assert result.ping_ms == 21.0
    assert "Retrying with another connection type" in messages
    assert ("ping_ms", 1_800_000.0) not in events  # the bogus value is never shown


def test_connection_error_falls_back_to_next_connection() -> None:
    def broken() -> Any:
        raise OSError("SSL: CERTIFICATE_VERIFY_FAILED")

    result = SpeedtestCliProvider(broken, lambda: FakeClient()).run_test()
    assert result.download_mbps == pytest.approx(95.5)


def test_no_reachable_server_anywhere() -> None:
    provider = SpeedtestCliProvider(
        lambda: FakeClient(ping=1_800_000.0), lambda: FakeClient(ping=1_800_000.0)
    )
    with pytest.raises(SpeedTestError, match="No speedtest.net server answered"):
        provider.run_test()


def test_all_connections_failing_reports_last_error() -> None:
    def offline() -> Any:
        raise OSError("<urlopen error [Errno 11001] getaddrinfo failed>")

    with pytest.raises(SpeedTestError, match="No internet connection"):
        SpeedtestCliProvider(offline, offline).run_test()


def test_default_tries_https_then_http(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[bool] = []

    def speedtest_class(secure: bool) -> FakeClient:
        created.append(secure)
        return FakeClient(ping=1_800_000.0 if secure else 15.0)

    monkeypatch.setitem(sys.modules, "speedtest", SimpleNamespace(Speedtest=speedtest_class))
    assert SpeedtestCliProvider().run_test().ping_ms == 15.0
    assert created == [True, False]
