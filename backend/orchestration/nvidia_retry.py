"""NVIDIA's free endpoints answer 429 or 503 when busy. Retry those, and recognise them when retries run out."""
from __future__ import annotations

import re

from langchain_nvidia_ai_endpoints._common import _NVIDIABaseClient
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RETRIES = 3
BACKOFF_SECONDS = 1.0  # waits about 0s, 2s, 4s
_BUSY = (429, 502, 503, 504)


def busy_retry() -> Retry:
    # Only these statuses: a timed-out or dropped request is not sent again here.
    return Retry(total=RETRIES, connect=0, read=0, other=0, status=RETRIES, status_forcelist=_BUSY,
                 allowed_methods=None, backoff_factor=BACKOFF_SECONDS, respect_retry_after_header=False,
                 raise_on_status=False)


def install() -> None:
    """Every ChatNVIDIA and NVIDIAEmbeddings call (streamed or not) goes through this session factory."""
    if getattr(_NVIDIABaseClient, "_retries_busy", False):
        return
    original = _NVIDIABaseClient._create_session

    def _create_session(self):
        session = original(self)
        session.mount("https://", HTTPAdapter(max_retries=busy_retry()))
        session.mount("http://", HTTPAdapter(max_retries=busy_retry()))
        return session

    _NVIDIABaseClient._create_session = _create_session
    _NVIDIABaseClient._retries_busy = True


def is_model_busy(exc: BaseException) -> bool:
    """The NVIDIA client raises a plain Exception that starts with the status, such as "[503] ..."."""
    return bool(re.match(rf"\[({'|'.join(map(str, _BUSY))})\]", str(exc)))
