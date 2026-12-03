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
    MARKDOWN = "markdown"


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


class DockerDaemonStatus(StrEnum):
    """Availability status of the local Docker CLI and daemon."""

    AVAILABLE = "AVAILABLE"
    NOT_INSTALLED = "NOT_INSTALLED"
    DAEMON_UNAVAILABLE = "DAEMON_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    ERROR = "ERROR"


class DockerPortMapping(BaseModel):
    """Represents a container port binding or exposed port."""

    host_ip: str | None = None
    host_port: int | None = Field(default=None, ge=1, le=65535)
    container_port: int = Field(ge=1, le=65535)
    protocol: str = "tcp"
    published: bool = False


class DockerContainerInfo(BaseModel):
    """Summary of a running Docker container and its ports."""

    container_id: str
    name: str
    image: str
    state: str = "running"
    ports: list[DockerPortMapping] = Field(default_factory=list)


class DockerInspectionResult(BaseModel):
    """Result of inspecting the local Docker daemon and containers."""

    status: DockerDaemonStatus
    containers: list[DockerContainerInfo] = Field(default_factory=list)
    error: str | None = None


class WslStatus(StrEnum):
    """Availability status of Windows Subsystem for Linux."""

    AVAILABLE = "AVAILABLE"
    UNSUPPORTED_PLATFORM = "UNSUPPORTED_PLATFORM"
    NOT_INSTALLED = "NOT_INSTALLED"
    NO_DISTROS = "NO_DISTROS"
    TIMEOUT = "TIMEOUT"
    ERROR = "ERROR"


class WslDistroInfo(BaseModel):
    """Represents an installed WSL distribution and its listening TCP ports."""

    name: str
    state: str
    version: int
    is_default: bool = False
    listening_ports: list[int] = Field(default_factory=list)


class WslInspectionResult(BaseModel):
    """Result of inspecting local WSL distributions and listening ports."""

    status: WslStatus
    distros: list[WslDistroInfo] = Field(default_factory=list)
    error: str | None = None


class WatchState(StrEnum):
    """High-level port state during continuous monitoring."""

    UP = "UP"
    MISMATCH = "MISMATCH"
    DOWN = "DOWN"


class WatchSample(BaseModel):
    """Single point-in-time snapshot of a monitored port."""

    timestamp: str
    host: str
    port: int = Field(ge=1, le=65535)
    state: WatchState
    pids: list[int] = Field(default_factory=list)
    processes: list[str] = Field(default_factory=list)
    ipv4_status: ConnectivityStatus | None = None
    ipv6_status: ConnectivityStatus | None = None
    latency_ms: float | None = None
    transition: str | None = None


class ComposePortSpec(BaseModel):
    """Parsed port entry from a Docker Compose service definition."""

    service: str
    raw: str
    host_ip: str | None = None
    host_port: int | None = Field(default=None, ge=1, le=65535)
    container_port: int = Field(ge=1, le=65535)
    protocol: str = "tcp"


class ComposeConflict(BaseModel):
    """Detected port conflict in a Docker Compose file or on the host."""

    port: int = Field(ge=1, le=65535)
    kind: str
    services: list[str] = Field(default_factory=list)
    owner: str | None = None
    message: str


class ComposeAnalysisResult(BaseModel):
    """Result of analyzing a Docker Compose file for port conflicts."""

    file_path: str
    services_scanned: int
    ports: list[ComposePortSpec] = Field(default_factory=list)
    conflicts: list[ComposeConflict] = Field(default_factory=list)
