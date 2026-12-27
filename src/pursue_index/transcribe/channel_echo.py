"""Cross-channel echo test for a finished transcript.

A dual-mono file sent as ``multichannel`` comes back with the same speech once
per channel. The one-word/adjacent-repeat test misses it when the engine merges
a few words into one utterance on one channel, so this compares the channels'
word sequences directly, which does not depend on utterance length.

Multichannel speaker labels start with the channel number (``1A``, ``2A``).
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

CHANNEL_ECHO_RATIO = 0.6
_MAX_WORDS_PER_CHANNEL = 5000
_CHANNEL_LABEL = re.compile(r"^(\d+)")


def _words(text: object) -> list[str]:
    return [w for w in str(text or "").casefold().split() if w.strip(".,?!;:\"'-")]


def channel_word_sequences(utterances: list[dict[str, object]]) -> dict[str, list[str]]:
    """Normalized words per channel, in utterance order, capped per channel."""
    seqs: dict[str, list[str]] = {}
    for u in utterances:
        match = _CHANNEL_LABEL.match(str(u.get("speaker") or ""))
        if match is None:
            continue
        seq = seqs.setdefault(match.group(1), [])
        if len(seq) < _MAX_WORDS_PER_CHANNEL:
            seq.extend(_words(u.get("text")))
    return {k: v[:_MAX_WORDS_PER_CHANNEL] for k, v in seqs.items()}


def channels_echo(utterances: list[dict[str, object]]) -> bool:
    """True when the two lowest-numbered channels carry near-identical words."""
    seqs = channel_word_sequences(utterances)
    if len(seqs) < 2:
        return False
    first, second = sorted(seqs, key=int)[:2]
    a, b = seqs[first], seqs[second]
    if not a or not b:
        return False
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= CHANNEL_ECHO_RATIO
