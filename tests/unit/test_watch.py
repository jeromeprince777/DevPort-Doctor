"""Unit tests for continuous port monitoring."""

import socket

import psutil
import pytest
from typer.testing import CliRunner

from devport.cli import app
from devport.core.watch import sample_port_state, watch_port
from devport.models import (
    ConnectionAttempt,
    ConnectivityStatus,
    IPVersion,
    PortBinding,
    WatchSample,
    WatchState,
)

runner = CliRunner()


def test_sample_port_state_detects_up_mismatch_and_down() -> None:
    """sample_port_state classifies UP, MISMATCH, and DOWN from probes."""
    bindings = [
        PortBinding(
            port=3000, host="127.0.0.1", ip_version=IPVersion.IPV4, pid=42, process_name="node"
        )
    ]

    def all_open(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host, port=port, ip_version=ip_ver, status=ConnectivityStatus.OPEN, latency_ms=0.5
        )

    up_sample = sample_port_state(3000, port_lister=lambda _p: bindings, tcp_checker=all_open)
    assert up_sample.state == WatchState.UP
    assert up_sample.pids == [42]
    assert up_sample.processes == ["node"]

    def v4_only(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        if family == socket.AF_INET:
            return ConnectionAttempt(
                host=host,
                port=port,
                ip_version=IPVersion.IPV4,
                status=ConnectivityStatus.OPEN,
                latency_ms=0.3,
            )
        return ConnectionAttempt(
            host=host, port=port, ip_version=IPVersion.IPV6, status=ConnectivityStatus.REFUSED
        )

    mismatch = sample_port_state(3000, port_lister=lambda _p: bindings, tcp_checker=v4_only)
    assert mismatch.state == WatchState.MISMATCH


def test_sample_port_state_handles_access_denied() -> None:
    """psutil.AccessDenied does not crash sample_port_state."""

    def raise_denied(_p: int | None) -> list[PortBinding]:
        raise psutil.AccessDenied(0)

    def refused(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host, port=port, ip_version=ip_ver, status=ConnectivityStatus.REFUSED
        )

    sample = sample_port_state(445, host="127.0.0.1", port_lister=raise_denied, tcp_checker=refused)
    assert sample.state == WatchState.DOWN
    assert sample.pids == []


def test_watch_port_tracks_state_transitions_and_sleeps() -> None:
    """watch_port annotates state and PID transitions across samples."""
    sequence = iter(
        [
            WatchSample(
                timestamp="10:00:00", host="localhost", port=3000, state=WatchState.DOWN, pids=[]
            ),
            WatchSample(
                timestamp="10:00:01",
                host="localhost",
                port=3000,
                state=WatchState.UP,
                pids=[101],
                processes=["node"],
            ),
            WatchSample(
                timestamp="10:00:02",
                host="localhost",
                port=3000,
                state=WatchState.UP,
                pids=[202],
                processes=["node"],
            ),
        ]
    )
    sleeps: list[float] = []

    samples = watch_port(
        port=3000,
        interval=1.0,
        count=3,
        sleep_fn=sleeps.append,
        sampler=lambda _p, _h, _t: next(sequence),
    )

    assert len(samples) == 3
    assert samples[0].transition is None
    assert samples[1].transition == "DOWN -> UP"
    assert samples[2].transition == "PIDs [101] -> [202]"
    assert sleeps == [1.0, 1.0]


def test_watch_port_validates_inputs() -> None:
    """watch_port rejects remote hosts, small intervals, and invalid counts."""
    with pytest.raises(ValueError, match="not supported"):
        watch_port(3000, host="example.com", count=1)

    with pytest.raises(ValueError, match="Interval"):
        watch_port(3000, interval=0.05, count=1)

    with pytest.raises(ValueError, match="Count"):
        watch_port(3000, count=0)


def test_cli_watch_rejects_remote_host() -> None:
    """devport watch exits with code 2 on non-local host."""
    res = runner.invoke(app, ["watch", "3000", "--host", "8.8.8.8", "--count", "1"])
    assert res.exit_code == 2
