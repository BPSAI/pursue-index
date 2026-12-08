"""Whether a release sentence is about the card itself or material beside it.

A card's description may say that its *accompanying* imagery, a video or an
enclosure was released earlier. That is a fact about the other material, and
reading it as a prior release of the card would be false. When the wording is
ambiguous the sentence counts as being about other material: a missed claim is
recoverable, a false one is published.
"""

from __future__ import annotations

import re

__all__ = ["is_about_other_material"]

_MEDIA = r"(?:imagery|images?|videos?|footage|photos?|photographs?|audio|recordings?)\b"

#: A sentence end, but not the dot of an initialism ("U.S. Navy").
_SENTENCE_END = re.compile(r"(?<!\b[A-Za-z])[.!?]\s+|\n")
#: ", accompanied by imagery, was": an aside between a subject and its verb.
_ASIDE = re.compile(r",[^,]*,(?=\s*(?:was|were)\s*$)", re.IGNORECASE)
#: "This video", "These infrared images": the card's own asset is the media.
_OWN_MEDIA = re.compile(rf"^\W*(?:this|these)\s+(?:\w+\s+)?{_MEDIA}", re.IGNORECASE)
_COMPANION = re.compile(r"\b(?:accompan\w+|attach(?:ed|ments?)|enclos(?:ed|ures?))\b", re.IGNORECASE)
_ANY_MEDIA = re.compile(rf"\b{_MEDIA}", re.IGNORECASE)


def is_about_other_material(text: str, start: int) -> bool:
    """Whether the release phrase at ``text[start:]`` describes other material.

    Only the wording before the phrase, within its sentence, names what was
    released.
    """
    subject = _ASIDE.sub("", _SENTENCE_END.split(text[:start])[-1])
    if _COMPANION.search(subject):
        return True
    return _ANY_MEDIA.search(_OWN_MEDIA.sub("", subject)) is not None
