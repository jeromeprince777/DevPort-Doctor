"""Continuous port monitoring logic."""

import time
from collections.abc import Callable
from datetime import datetime

import psutil

from devport.core.engine import PortLister, TcpChecker, targets_for_host, validate_local_target
from devport.inspectors.connectivity import check_tcp_connection
from devport.inspectors.ports import list_listening_ports
from devport.models import (
    ConnectionAttempt,
    ConnectivityStatus,
    IPVersion,
    WatchSample,
    WatchState,
)


def _derive_watch_state(attempts: list[ConnectionAttempt]) -> WatchState:
    """Classify overall reachability from IPv4/IPv6 probe attempts."""
    open_count = sum(1 for a in attempts if a.status == ConnectivityStatus.OPEN)
    if open_count == len(attempts):
        return WatchState.UP
    if open_count > 0:
        return WatchState.MISMATCH
    return WatchState.DOWN


def sample_port_state(
    port: int,
    host: str = "localhost",
    timeout: float = 1.5,
    port_lister: PortLister = list_listening_ports,
    tcp_checker: TcpChecker = check_tcp_connection,
) -> WatchSample:
    """Capture a single point-in-time snapshot of listeners and TCP reachability."""
    normalized_host = validate_local_target(host, port)

    try:
        bindings = port_lister(port)
    except psutil.AccessDenied:
        bindings = []

    pids = sorted({b.pid for b in bindings if b.pid is not None})
    processes = sorted(
        {"<access denied>" if b.access_denied else (b.process_name or "unknown") for b in bindings}
    )

    attempts = [
        tcp_checker(target_host, port, timeout, family)
        for target_host, family in targets_for_host(normalized_host)
    ]

    ipv4_attempt = next((a for a in attempts if a.ip_version == IPVersion.IPV4), None)
    ipv6_attempt = next((a for a in attempts if a.ip_version == IPVersion.IPV6), None)
    latencies = [a.latency_ms for a in attempts if a.latency_ms is not None]

    return WatchSample(
        timestamp=datetime.now().strftime("%H:%M:%S"),
        host=normalized_host,
        port=port,
        state=_derive_watch_state(attempts),
        pids=pids,
        processes=processes,
        ipv4_status=ipv4_attempt.status if ipv4_attempt else None,
        ipv6_status=ipv6_attempt.status if ipv6_attempt else None,
        latency_ms=min(latencies) if latencies else None,
    )


def watch_port(
    port: int,
    host: str = "localhost",
    interval: float = 2.0,
    count: int | None = None,
    timeout: float = 1.5,
    on_sample: Callable[[WatchSample], None] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    sampler: Callable[[int, str, float], WatchSample] = sample_port_state,
) -> list[WatchSample]:
    """Continuously sample a local port and annotate state transitions."""
    normalized_host = validate_local_target(host, port)
    if interval < 0.2:
        raise ValueError(f"Interval must be at least 0.2 seconds, got {interval}")
    if count is not None and count < 1:
        raise ValueError(f"Count must be at least 1, got {count}")

    samples: list[WatchSample] = []
    previous_state: WatchState | None = None
    previous_pids: list[int] | None = None

    iteration = 0
    while count is None or iteration < count:
        sample = sampler(port, normalized_host, timeout)

        if previous_state is not None and sample.state != previous_state:
            sample.transition = f"{previous_state.value} -> {sample.state.value}"
        elif previous_pids is not None and sample.pids != previous_pids:
            sample.transition = f"PIDs {previous_pids or ['none']} -> {sample.pids or ['none']}"

        previous_state = sample.state
        previous_pids = sample.pids
        samples.append(sample)

        if on_sample is not None:
            on_sample(sample)

        iteration += 1
        if count is None or iteration < count:
            sleep_fn(interval)

    return samples
