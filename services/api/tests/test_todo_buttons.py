from __future__ import annotations

from uuid import UUID, uuid4

from budbyte_api.models import Commitment
from budbyte_api.queue import Job
from budbyte_api.telegram.todo_buttons import checkin_buttons, compose_edit, nudge_buttons

A, B = uuid4(), uuid4()


def _row(cid: UUID, title: str) -> Commitment:
    return Commitment(id=cid, title=title)


def _press(data: str, text: str | None, buttons: list[list[tuple[str, str]]]) -> Job:
    job: Job = {"data": data}
    if text is not None:
        job |= {"message_text": text, "message_buttons": [[list(b) for b in r] for r in buttons]}
    return job


def test_callback_data_fits_telegrams_64_bytes() -> None:
    rows = nudge_buttons(A) + checkin_buttons([_row(A, "x" * 200)], _row(B, "y"))
    assert all(len(data.encode()) <= 64 for row in rows for _, data in row)
    assert all(len(label) <= 45 for row in rows for label, _ in row)


def test_a_press_removes_only_that_todos_buttons() -> None:
    buttons = checkin_buttons([_row(A, "Rent"), _row(B, "Sam")], None)
    edit = compose_edit(_press(f"todo:d:{A}", "Today", buttons), "Done: Rent ✅")
    assert edit.text == "Today\n\nDone: Rent ✅"
    assert edit.buttons == [[("✅ Sam", f"todo:d:{B}")]]
    edit = compose_edit(_press(f"todo:s:{A}", "Now: Rent", nudge_buttons(A)), "Snoozed")
    assert edit.buttons is None


def test_missing_or_long_originals() -> None:
    assert compose_edit(_press(f"todo:d:{A}", None, []), "Done").text == "Done"
    edit = compose_edit(_press(f"todo:d:{A}", "x" * 4090, nudge_buttons(A)), "Done: Rent ✅")
    assert (len(edit.text), edit.followup) == (4090, "Done: Rent ✅")
