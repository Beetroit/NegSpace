"""Cache-primed multi-lens negative-space sweeper."""

from negspace.lenses.registry import LENS_SPECS, SYSTEM_PROMPT, build_lens_messages
from negspace.lenses.runner import MergedCandidate, run_lens_sweeps

__all__ = [
    "LENS_SPECS",
    "MergedCandidate",
    "SYSTEM_PROMPT",
    "build_lens_messages",
    "run_lens_sweeps",
]
