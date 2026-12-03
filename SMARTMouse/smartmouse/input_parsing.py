from __future__ import annotations


def parse_repeat_count_input(text: str, fallback: int) -> int:
    value = text.strip()
    if not value:
        return 0

    try:
        parsed = int(value)
    except ValueError:
        return max(fallback, 0)
    return max(parsed, 0)
