from __future__ import annotations

# Hermes owns hermes_plugins.<slug>.* per profile and evicts it on reload;
# a top-level hermes_tag would outlive the adapter it wraps.
from .src.hermes_tag import register

__all__ = ["register"]
