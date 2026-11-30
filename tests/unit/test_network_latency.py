"""Tests for the network latency recorder and the signal indicator states."""

import http.server
import threading
import time

import pytest
from PyQt6.QtWidgets import QApplication

from neoarch.backend.services import network_latency
from neoarch.frontend.components.signal_indicator import SignalIndicator, _state_for, _fmt


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture(autouse=True)
def _clean_recorder():
    network_latency._recorder._samples = []
    network_latency._recorder._consecutive_failures = 0
    network_latency._conn_state["online"] = True
    network_latency._conn_state["failures"] = 0
    network_latency._conn_state["last_http_success"] = 0.0
    yield
    network_latency._recorder._samples = []
    network_latency._recorder._consecutive_failures = 0
    network_latency._conn_state["online"] = True
    network_latency._conn_state["failures"] = 0
    network_latency._conn_state["last_http_success"] = 0.0


def test_average_rolling_window():
    network_latency.record(0.2)
    network_latency.record(0.4)
    assert network_latency.average() == pytest.approx(0.3)


def test_average_keeps_last_n_samples():
    for _ in range(15):
        network_latency.record(0.2)
    assert len(network_latency._recorder._samples) == network_latency._MAX_SAMPLES
    assert network_latency.average() == pytest.approx(0.2)


def test_single_failure_keeps_previous_signal():
    network_latency.record(0.1)
    network_latency.record_failure()
    assert network_latency.average() == pytest.approx(0.1)


def test_consecutive_failures_map_to_no_signal():
    network_latency.record(0.1)
    network_latency.record(0.1)
    network_latency.record_failure()
    network_latency.record_failure()
    assert network_latency.average() is None


def test_recent_http_success_overrides_socket_offline():
    network_latency._conn_state["online"] = False
    assert network_latency.is_online() is False
    network_latency.record(0.2)
    assert network_latency.is_online() is True


def test_stale_http_success_does_not_mask_offline():
    network_latency._conn_state["online"] = False
    network_latency._conn_state["last_http_success"] = 0.0
    assert network_latency.is_online() is False


def test_socket_check_falls_back_across_targets(monkeypatch):
    import socket

    class _FakeSock:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    calls = []
    fails = iter([True, False])

    def fake_create_connection(target, timeout=None):
        calls.append(target)
        if next(fails):
            raise OSError("filtered")
        return _FakeSock()

    monkeypatch.setattr(network_latency.socket, "create_connection",
                        fake_create_connection)
    assert network_latency._socket_check() is True
    assert calls == list(network_latency._SOCKET_CHECK_TARGETS[:2])


def test_socket_check_offline_when_all_targets_fail(monkeypatch):
    import socket

    def fake_create_connection(target, timeout=0):
        raise OSError("filtered")

    monkeypatch.setattr(network_latency.socket, "create_connection",
                        fake_create_connection)
    assert network_latency._socket_check() is False


def test_socket_failures_do_not_override_recent_http_success(monkeypatch):
    """Raw socket failures must not fire a false offline state."""
    monkeypatch.setattr(network_latency, "_socket_check", lambda: False)
    network_latency._conn_state["online"] = True
    network_latency._conn_state["failures"] = 0
    network_latency.record(0.2)

    for _ in range(network_latency._SOCKET_DEBOUNCE_FAILURES + 2):
        network_latency._connectivity_tick()

    assert network_latency._conn_state["online"] is True
    assert network_latency.is_online() is True


def test_stale_http_success_with_socket_failures_goes_offline(monkeypatch):
    """Real outages are still detected once HTTP has been stale for a while."""
    monkeypatch.setattr(network_latency, "_socket_check", lambda: False)
    network_latency._conn_state["online"] = True
    network_latency._conn_state["failures"] = 0
    network_latency._conn_state["last_http_success"] = time.monotonic() - (
        network_latency._HTTP_SUCCESS_STALE_SECS + 1)

    for _ in range(network_latency._SOCKET_DEBOUNCE_FAILURES):
        network_latency._connectivity_tick()

    assert network_latency.is_online() is False


def test_configured_proxy_counts_as_connectivity(monkeypatch):
    """Proxy-only networks must not be flagged offline by raw IP checks."""
    from neoarch.backend.services import network

    monkeypatch.setattr(network, "proxy_enabled", lambda: True)
    monkeypatch.setattr(network, "proxy_reachable", lambda: True)

    def fake_create_connection(target, timeout=None):
        raise OSError("direct egress filtered")

    monkeypatch.setattr(network_latency.socket, "create_connection",
                        fake_create_connection)
    assert network_latency._socket_check() is True


def test_probe_urls_rotate():
    """A single blocked probe endpoint cannot keep HTTP success stale."""
    network_latency._probe_index = 0
    expected = list(network_latency._PROBE_URLS)
    got = [network_latency._next_probe_url() for _ in range(len(expected) + 1)]
    assert got == expected + [expected[0]]
    network_latency._probe_index = 0


def test_indicator_does_not_report_false_offline(qapp, monkeypatch):
    """The header bar stays online and emits no warning on filtered egress."""
    monkeypatch.setattr(network_latency, "_socket_check", lambda: False)
    network_latency._conn_state["online"] = True
    network_latency._conn_state["failures"] = 0
    network_latency.record(0.2)

    indicator = SignalIndicator()
    events = []
    indicator.no_signal.connect(lambda: events.append("offline"))
    indicator.connection_restored.connect(lambda: events.append("restored"))
    for _ in range(network_latency._SOCKET_DEBOUNCE_FAILURES + 2):
        network_latency._connectivity_tick()
        indicator.refresh_state()

    assert indicator.is_online() is True
    assert events == []
    indicator.deleteLater()


def test_install_patches_urlopen_and_records_latency():
    if network_latency._recorder._installed:
        pytest.skip("already installed by app import")
    network_latency.install()

    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        import urllib.request

        urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=5).read()
    finally:
        server.shutdown()
        thread.join()

    avg = network_latency.average()
    assert avg is not None
    assert avg < 5.0


def test_http_error_response_is_not_a_network_failure():
    """A 404 means the server answered: the link is fine, not disconnected."""
    import urllib.error
    import urllib.request

    if not network_latency._recorder._installed:
        network_latency.install()

    server = http.server.HTTPServer(("127.0.0.1", 0),
                                    http.server.SimpleHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        network_latency.record(0.1)
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(
                f"http://127.0.0.1:{server.server_port}/__missing__", timeout=5)
        assert network_latency._recorder._consecutive_failures == 0
        assert network_latency.average() is not None
    finally:
        server.shutdown()
        thread.join()


def test_probe_records_success_and_failure():
    if not network_latency._recorder._installed:
        network_latency.install()

    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        network_latency.probe(f"http://127.0.0.1:{server.server_port}/", timeout=5)
        assert network_latency.average() is not None
        assert network_latency.average() < 5.0
    finally:
        server.shutdown()
        thread.join()

    network_latency.probe("http://127.0.0.1:1/", timeout=2)
    network_latency.probe("http://127.0.0.1:1/", timeout=2)  # 2nd consecutive failure
    assert network_latency.average() is None


def test_state_mapping():
    assert _state_for(None) == "nosignal"
    assert _state_for(0.1) == "high"
    assert _state_for(0.5) == "medium"
    assert _state_for(1.0) == "low"
    assert _state_for(2.1) == "low"


def test_format_seconds():
    assert _fmt(0.42) == "420 ms"
    assert _fmt(1.25) == "1.2 s"
    assert _fmt(None) == ""
