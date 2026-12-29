from __future__ import annotations

import pytest

from budbyte_api.graphs.state import TodoContext
from budbyte_api.graphs.todo_reply import confirmation, denies, promises_twice


@pytest.mark.parametrize(
    "reply",
    [
        # The first four are real replies (live bot and reproduction, 2026-12-28).
        "I see you added a Stretch task for today at 5:16 pm. I can't set a reminder yet, but "
        "I'll note you'd like one in 2 minutes.",
        "Stretch added for 5:16 pm. I can\u2019t set a reminder yet, that\u2019s coming soon.",
        "Your Stretch is set for 5:16 pm! I can\u2019t set a reminder yet, but a timer will do.",
        "Got it — I cannot nudge you, though.",
        "Reminders aren't something I can do yet.",
        "I'm not able to add that to your list.",
        "That's coming soon!",
        "I still can't set reminders, sorry.",
        "I'm currently unable to set reminders.",
        "I unfortunately can't remind you.",
        "Reminders can't be set yet.",
        "I don't yet have a way to nudge you.",
    ],
)
def test_denials(reply: str) -> None:
    assert denies(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "Got it, “Stretch” added for today at 5:16 pm. 😊",
        "Your reminder is set for 11:00 pm; it comes at 8:00 am, after quiet hours.",
        "Added! I can't wait to hear how it goes.",
        "Done. If you can't make it, just tell me and I'll move it.",
        "Rent is ticked off. Nice work!",
        "Your reminder is set, so you can't miss it.",
        "I hope you can't forget it now: the reminder is set.",
        "I\u2019ll nudge you at 3:00 pm so you don't have to remember.",
    ],
)
def test_honest_replies_pass(reply: str) -> None:
    assert not denies(reply)


@pytest.mark.parametrize(
    "reply",
    [
        # Real replies from the live bot, 2026-12-29.
        "Stretch is on the list with a reminder set for 8:00 am because of quiet hours. I've also "
        "set a reminder for you in 2 minutes.",
        "Added with a reminder, and I'll ping you again in 2 minutes.",
        "Added (reminder set), and I\u2019ll also ping you in 2 minutes",
        "It's set. I will nudge you in 2 minutes as well.",
    ],
)
def test_two_promises_for_one_reminder(reply: str) -> None:
    assert promises_twice(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "Stretch is added, I'll remind you at 5:16 pm.",
        "Your reminder is set for 3:00 pm.",
        "Added! I've also ticked off the milk.",
        "Done. I also like stretching. Your reminder is set.",
    ],
)
def test_one_promise_is_fine(reply: str) -> None:
    assert not promises_twice(reply)


def test_the_confirmation_repeats_the_facts() -> None:
    one = TodoContext(mode="changed", lines=["Added: Stretch · today 5:16 pm (reminder set)"])
    assert confirmation(one) == "Got it. Added: Stretch · today 5:16 pm (reminder set)"
    two = TodoContext(mode="changed", lines=["Added: A", "Ticked off: B"], zone_hint=True)
    text = confirmation(two)
    assert text is not None
    assert text.startswith("Got it:\nAdded: A\nTicked off: B\n")
    assert "/timezone" in text


@pytest.mark.parametrize(
    "todo",
    [
        None,
        TodoContext(mode="none", lines=[]),
        TodoContext(mode="list", lines=["Pay rent"]),
        TodoContext(mode="changed", lines=["Added: A", "Not changed: could not tell"]),
    ],
)
def test_no_confirmation_unless_everything_worked(todo: TodoContext | None) -> None:
    assert confirmation(todo) is None
