"""Keeps the log to what's worth reading: problems, not every request that went fine."""

from __future__ import annotations

import logging


class _FailedRequestsOnly(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn's access log arguments: client, method, path, HTTP version, status.
        args = record.args
        if not isinstance(args, tuple) or len(args) != 5:
            return True
        status = args[4]
        return not isinstance(status, int) or status >= 400


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").addFilter(_FailedRequestsOnly())
