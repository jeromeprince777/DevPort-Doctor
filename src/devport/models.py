"""Structured Pydantic models for DevPort Doctor diagnostics."""

from enum import StrEnum

from pydantic import BaseModel, Field


class IPVersion(StrEnum):
    """IP protocol family."""

    IPV4 = "IPv4"
    IPV6 = "IPv6"


class PortBinding(BaseModel):
    """Represents a listening TCP socket and its owning process."""

    port: int = Field(ge=1, le=65535)
    host: str
    ip_version: IPVersion
    pid: int | None = None
    process_name: str | None = None
    status: str = "LISTEN"
    access_denied: bool = False


class ConnectivityStatus(StrEnum):
    """Outcome of a single TCP connection attempt."""

    OPEN = "OPEN"
    REFUSED = "REFUSED"
    TIMEOUT = "TIMEOUT"
    ERROR = "ERROR"


class ConnectionAttempt(BaseModel):
    """Result of testing TCP reachability to a host and port."""

    host: str
    port: int = Field(ge=1, le=65535)
    ip_version: IPVersion
    status: ConnectivityStatus
    latency_ms: float | None = None
    error: str | None = None


class CheckStatus(StrEnum):
    """Status of an individual diagnostic check."""

    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    SKIP = "SKIP"
    UNKNOWN = "UNKNOWN"


class ReportFormat(StrEnum):
    """Supported diagnostic report output formats."""

    TERMINAL = "terminal"
    JSON = "json"


class CheckResult(BaseModel):
    """Structured result for a single diagnostic check."""

    check_id: str
    title: str
    status: CheckStatus
    message: str
    evidence: list[str] = Field(default_factory=list)
    recommendation: str | None = None
    duration_ms: float = 0.0


class DiagnosticReport(BaseModel):
    """Aggregated diagnostic report for a local target host and port."""

    target: str
    host: str
    port: int = Field(ge=1, le=65535)
    checks: list[CheckResult] = Field(default_factory=list)
    likely_cause: str
    recommendation: str
    bindings: list[PortBinding] = Field(default_factory=list)
    connectivity: list[ConnectionAttempt] = Field(default_factory=list)
