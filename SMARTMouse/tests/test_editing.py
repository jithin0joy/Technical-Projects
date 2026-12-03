import unittest

from smartmouse.editing import move_steps
from smartmouse.models import EventBlock, Script, SmartEvent
from smartmouse.storage import script_from_dict, script_to_dict


class MoveStepsTests(unittest.TestCase):
    def test_append_preserves_order_gaps_identity_and_delay(self):
        first = SmartEvent(type="key_press", key="a", time_offset=3)
        last = SmartEvent(type="delay", time_offset=8.25, delay_ms=350)
        remaining = SmartEvent(time_offset=4)
        source = EventBlock(events=[last, remaining, first])
        prior = SmartEvent(time_offset=10)
        destination = EventBlock(events=[prior])
        self.assertEqual(move_steps(source, destination, {first.id, last.id}), 2)
        self.assertEqual(source.events, [remaining])
        self.assertEqual(remaining.time_offset, 4)
        self.assertEqual(destination.events, [prior, first, last])
        self.assertEqual([e.time_offset for e in destination.events], [10, 10, 15.25])
        self.assertEqual(last.delay_ms, 350)
        restored = script_from_dict(script_to_dict(Script(blocks=[source, destination])))
        self.assertEqual(restored.blocks, [source, destination])

    def test_empty_destination_starts_at_zero_and_ties_are_stable(self):
        events = [SmartEvent(time_offset=7), SmartEvent(time_offset=7), SmartEvent(time_offset=9)]
        source, destination = EventBlock(events=list(events)), EventBlock()
        move_steps(source, destination, {e.id for e in events})
        self.assertEqual(destination.events, events)
        self.assertEqual([e.time_offset for e in events], [0, 0, 2])
        self.assertEqual(source.events, [])

    def test_invalid_moves_do_not_mutate_either_block(self):
        event = SmartEvent(time_offset=5)
        source = EventBlock(events=[event])
        destination = EventBlock()
        with self.assertRaises(ValueError):
            move_steps(source, source, {event.id})
        with self.assertRaises(ValueError):
            move_steps(source, destination, {event.id, "missing"})
        destination.events.append(SmartEvent(id=event.id))
        with self.assertRaises(ValueError):
            move_steps(source, destination, {event.id})
        self.assertEqual(source.events, [event])
        self.assertEqual(event.time_offset, 5)

    def test_no_selection_is_noop(self):
        source, destination = EventBlock(events=[SmartEvent()]), EventBlock()
        self.assertEqual(move_steps(source, destination, set()), 0)
        self.assertEqual(len(source.events), 1)


if __name__ == "__main__":
    unittest.main()
