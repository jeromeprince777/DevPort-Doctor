"""Shared configuration defaults and constraints for DevPort Doctor."""

APP_NAME = "DevPort Doctor"
DEFAULT_CONNECT_TIMEOUT = 2.5
DEFAULT_SUBPROCESS_TIMEOUT = 5.0
MIN_TIMEOUT = 0.1
MAX_TIMEOUT = 30.0

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})
