from datetime import datetime
from typing import Optional


def to_iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """
    Serializes a datetime to an ISO-8601 string guaranteed to indicate UTC
    with a 'Z' suffix if timezone info is naive.
    """
    if dt is None:
        return None
    iso = dt.isoformat()
    if dt.tzinfo is None and not iso.endswith("Z"):
        return iso + "Z"
    return iso
