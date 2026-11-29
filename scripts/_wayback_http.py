"""Request identity for the Wayback script's outbound HTTP calls."""

from __future__ import annotations

__all__ = ["USER_AGENT"]

# Cloudflare's Bot Management blocks the default ``Python-urllib/3.x``
# User-Agent as a suspected scraper — even on our OWN site. The first
# real-world run of this workflow (2026-05-17 commit 21886ca) failed
# with ``HTTP Error 403: Forbidden`` on the sitemap fetch for exactly
# this reason. Mozilla-style UA with our project identifier bypasses
# the default block while still being honest about who's calling.
USER_AGENT = (
    "Mozilla/5.0 (compatible; pursueindex-wayback/1.0; "
    "+https://pursueindex.com)"
)
