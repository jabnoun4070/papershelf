"""Safe connections on every computer. Windows fetches some root certificates only when its own browser needs them, so a program can be refused by a site that a browser opens. The list of Mozilla fills that gap; what Windows trusts stays trusted."""
from __future__ import annotations

import ssl
from pathlib import Path

ROOTS = Path(__file__).parent / "certs" / "roots.pem"
_own = ssl.create_default_context


def context(*a, **k) -> ssl.SSLContext:
    c = _own(*a, **k)
    if not a and not k:                         # certificates given by hand are the only ones that count
        try:
            c.load_verify_locations(str(ROOTS))
        except (OSError, ssl.SSLError):         # without it, everything is as before
            pass
    return c


def ready() -> None:
    """Every https question of this program uses it."""
    ssl._create_default_https_context = context
