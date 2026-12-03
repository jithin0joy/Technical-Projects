"""Script edits that preserve event identity and relative recorded timing."""
from smartmouse.models import EventBlock


def move_steps(source: EventBlock, destination: EventBlock, event_ids: set[str]) -> int:
    if source.id == destination.id:
        raise ValueError("Choose a different destination block.")
    selected = sorted((event for event in source.events if event.id in event_ids),
                      key=lambda event: event.time_offset)
    if not selected:
        return 0
    if {event.id for event in selected} != event_ids:
        raise ValueError("The selected steps have changed. Select them again.")
    if event_ids.intersection(event.id for event in destination.events):
        raise ValueError("The destination already contains one of the selected steps.")
    # Equal offsets sort stably: existing destination events precede appended ones.
    end = max((event.time_offset for event in destination.events), default=0.0)
    start = selected[0].time_offset
    for event in selected:
        event.time_offset = end + (event.time_offset - start)
    source.events = [event for event in source.events if event.id not in event_ids]
    destination.events.extend(selected)
    return len(selected)
