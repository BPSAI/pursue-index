"""Whether a release sentence is about the card itself or material beside it.

A card's description may say that its *accompanying* imagery, a video, an
appendix or an enclosure was released earlier. That is a fact about the other
material, and reading it as a prior release of the card would be false. When the
wording is ambiguous the sentence counts as being about other material: a missed
claim is recoverable, a false one is published.
"""

from __future__ import annotations

import re

__all__ = ["is_about_other_material"]

_MEDIA = r"(?:imagery|images?|videos?|footage|photos?|photographs?|audio|recordings?)\b"
_PART = r"(?:attachments?|enclosures?|appendix|appendices|appendixes|annex(?:es)?|exhibits?)\b"

#: "Appendix B." ends a sentence; the dot of an initialism ("U.S. Navy") does not.
_LETTERED_PART = "|".join(
    rf"(?<={noun}\s[A-Za-z])" for noun in ("appendix", "annex", "exhibit", "enclosure", "attachment")
)
_SENTENCE_END = re.compile(rf"(?:(?<!\b[A-Za-z])|{_LETTERED_PART})[.!?]\s+|\n", re.IGNORECASE)
#: ", accompanied by imagery, was": an aside between a subject and its verb.
_ASIDE = re.compile(r",[^,]*,(?=\s*(?:was|were)\s*$)", re.IGNORECASE)
#: "This video", "While these infrared images": the card's own asset is the media.
_OWN_MEDIA = re.compile(
    rf"^\W*(?:(?:while|although|though)\s+)?(?:this|these)\s+(?:\w+\s+)?{_MEDIA}", re.IGNORECASE
)
_COMPANION = re.compile(rf"\b(?:accompan\w+|attached|enclosed|{_PART})", re.IGNORECASE)
_ANY_MEDIA = re.compile(rf"\b{_MEDIA}", re.IGNORECASE)
#: "It was": what was released is named in the sentence before.
_PRONOUN = re.compile(r"^\W*(?:it|they)\b", re.IGNORECASE)
#: "previously released infrared imagery": what was released follows the phrase.
_NOUN_AFTER = re.compile(
    rf"\s+(?:(?!(?:in|on|by|as|with|and|to|at|from|under)\b)[\w-]+\s+){{0,2}}(?:{_MEDIA}|{_PART})",
    re.IGNORECASE,
)
#: "This is a previously released video": that noun is the card.
_THIS_IS = re.compile(r"^\W*(?:this|these)\s+(?:is|are)\s+(?:an?\s+)?$", re.IGNORECASE)


def _names_other_material(subject: str) -> bool:
    if _COMPANION.search(subject):
        return True
    return _ANY_MEDIA.search(_OWN_MEDIA.sub("", subject)) is not None


def is_about_other_material(text: str, start: int, end: int) -> bool:
    """Whether the release phrase at ``text[start:end]`` describes other material.

    What was released is named by the wording before the phrase, within its
    sentence, or by the noun the phrase qualifies. A sentence that opens with a
    pronoun takes its subject from the sentence before.
    """
    sentences = _SENTENCE_END.split(text[:start])
    subject = _ASIDE.sub("", sentences[-1])
    if _NOUN_AFTER.match(text, end) and not _THIS_IS.match(subject):
        return True
    if _PRONOUN.match(subject) and len(sentences) > 1 and _names_other_material(sentences[-2]):
        return True
    return _names_other_material(subject)
