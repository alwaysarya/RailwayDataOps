"""Combiner reference implementation.

A combiner would run locally on each mapper's output to pre-aggregate identical
keys before they are shuffled. For RailGuard the reducer's work is dominated by
de-duplication, so a combiner that emits the first value per identical key is a
valid optimisation. Hadoop Streaming combiners must not change the semantic
output of the job; this helper preserves that invariant.
"""
from typing import Iterable, List


def combine(key: str, values: Iterable[str]) -> List[str]:
    """Emit at most one value per key (identical records collapse to one)."""
    seen = set()
    out = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out
