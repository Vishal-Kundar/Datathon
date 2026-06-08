"""Backend factory — selects mock vs real implementations and the roles to load."""
from __future__ import annotations
import os
from typing import Dict

from .base import Backend


def make_backends(roles=None, impl=None) -> Dict[str, Backend]:
    """Instantiate (but not yet load) the requested role backends.

    roles: iterable of {"mt","asr","tts","ner"}; default from env KANNADA_ROLES or all.
    impl : "mock" (default) or "real"; from env KANNADA_IMPL.
    """
    impl = impl or os.environ.get("KANNADA_IMPL", "mock")
    if roles is None:
        roles = os.environ.get("KANNADA_ROLES", "mt,asr,tts,ner").split(",")
    roles = [r.strip() for r in roles if r.strip()]

    if impl == "real":
        try:
            from . import real as mod
        except Exception as e:  # real deps not present -> fall back to mock
            import logging
            logging.warning("KANNADA_IMPL=real but real backends unavailable (%s); using mock.", e)
            from . import mock as mod
    else:
        from . import mock as mod

    registry = mod.BACKENDS
    return {r: registry[r]() for r in roles if r in registry}
