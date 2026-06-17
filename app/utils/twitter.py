import re

TWITTER_STATUS_RE = re.compile(r"(?:twitter\.com|x\.com)/[^/]+/status/(\d+)")


def clean_handle(value: str) -> str:
    value = value.strip()
    if not value:
        return value
    if value.startswith("@"):
        return value[1:]
    if "twitter.com/" in value or "x.com/" in value:
        parts = value.rstrip("/").split("/")
        return parts[-1] if parts else value
    return value


def extract_post_id(value: str) -> str:
    value = value.strip()
    match = TWITTER_STATUS_RE.search(value)
    if match:
        return match.group(1)
    return value


def canonical_profile_url(username: str | None) -> str | None:
    if not username:
        return None
    return f"https://x.com/{username.lstrip('@')}"


def canonical_post_url(username: str | None, post_id: str | None) -> str | None:
    if not post_id:
        return None
    if username:
        return f"https://x.com/{username.lstrip('@')}/status/{post_id}"
    return f"https://x.com/i/web/status/{post_id}"
