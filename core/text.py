"""Small text derivations shared by more than one model.

`initials` is rendered for staff in the top bar and for students in the
directory, the registration preview and the profile card. One implementation
keeps the three avatars identical; two would drift.
"""

from __future__ import annotations


def initials_for(full_name: str, fallback: str = "") -> str:
    """Two-letter monogram, e.g. "Joyce Muthoni" -> "JM".

    A single-word name yields its first two letters. An empty name falls back
    to the first two characters of `fallback` (an email, in practice) so an
    avatar is never blank.
    """
    parts = [part for part in full_name.split() if part]
    if not parts:
        return fallback[:2].upper()
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()
