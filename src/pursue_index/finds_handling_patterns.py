"""Text patterns for details an entry must not carry (rule 4.3, warnings only).

US phone numbers, street addresses, and an `AAP Person <n>` label followed
by a capitalized personal name. A warning names the line and the kind of
pattern, never the matched text.
"""

from __future__ import annotations

import re

# Hyphen, en dash and em dash, as a regex character-class body.
_DASHES = "\\-" + chr(0x2013) + chr(0x2014)
_NAME = r"[A-Z][a-z]+(?:\s+[A-Z]\.)?(?:\s+[A-Z][a-z]+)"
_HANDLING_PATTERNS = (
    (
        "a US phone number",
        re.compile(r"(?<![\d.-])(?:\+?1[\s.-])?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?!\d)"),
    ),
    (
        "a street address",
        re.compile(
            r"\b\d{1,5}\s+(?:[NSEW]\.?\s+)?(?:[A-Z][a-z]+\.?\s+){1,3}"
            r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Court|Ct|"
            r"Highway|Hwy|Parkway|Pkwy|Place|Pl)\b"
        ),
    ),
    (
        "an AAP Person label followed by a personal name",
        re.compile(rf"\bAAP Person\s+\d+(?:\s+{_NAME}|\s*[,(:{_DASHES}]\s*\(?[A-Z][a-z]+)"),
    ),
)


def handling_warnings(text: str) -> list[str]:
    """One `v2 4.3` warning per line and pattern kind found.

    Reports only: published records are kept as the source has them; this
    check never drives redaction.
    """
    warnings: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        for label, pattern in _HANDLING_PATTERNS:
            if pattern.search(line):
                warnings.append(
                    f"v2 4.3: line {number}: contains {label}; remove it or refer to the "
                    "person by role"
                )
    return warnings
