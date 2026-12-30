"""ProfileService with an in-memory store and a scripted gateway (spec 4.11)."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

import pytest

from budbyte_api.graphs.prompts import load_prompt, prompt_version
from budbyte_api.llm.types import (
    AllProvidersFailed,
    LLMGateway,
    LLMRequest,
    LLMResult,
    QuotaExhausted,
    Usage,
)
from budbyte_api.memory.profile import (
    MAX_MARKDOWN,
    ProfileDraft,
    ProfileRevisionRow,
    ProfileService,
    ProfileTx,
    ProposalNotFound,
    StaleProposal,
    VersionConflict,
    drop_refused,
    propose_request,
)
from budbyte_api.queue import Lane

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
USER = uuid4()


class FakeTx:
    def __init__(self, s: FakeStore) -> None:
        self.s = s

    async def get_profile(self, user_id: UUID) -> tuple[str, int, datetime] | None:
        return self.s.profiles.get(user_id)

    async def write_profile(
        self, user_id: UUID, markdown: str, expected_version: int, now: datetime
    ) -> int | None:
        cur = self.s.profiles.get(user_id)
        if (cur[1] if cur else 0) != expected_version:
            return None
        self.s.profiles[user_id] = (markdown, expected_version + 1, now)
        return expected_version + 1

    async def add_revision(
        self,
        user_id: UUID,
        *,
        author: str,
        status: str,
        reason: str,
        before: str,
        after: str,
        now: datetime,
    ) -> UUID:
        row = ProfileRevisionRow(
            uuid4(),
            author,
            status,
            reason,
            before,
            after,
            now,
            now if status != "proposed" else None,
        )
        self.s.revs.append((user_id, row))
        return row.id

    async def add_proposal(
        self, user_id: UUID, *, reason: str, before: str, after: str, now: datetime
    ) -> UUID | None:
        if self.s.race_on_proposal:
            return None
        return await self.add_revision(
            user_id,
            author="budbyte",
            status="proposed",
            reason=reason,
            before=before,
            after=after,
            now=now,
        )

    async def get_revision(self, user_id: UUID, revision_id: UUID) -> ProfileRevisionRow | None:
        return next((r for u, r in self.s.revs if u == user_id and r.id == revision_id), None)

    async def set_status(
        self, user_id: UUID, revision_id: UUID, status: str, decided_at: datetime | None
    ) -> None:
        for i, (u, r) in enumerate(self.s.revs):
            if u == user_id and r.id == revision_id:
                self.s.revs[i] = (u, replace(r, status=status, decided_at=decided_at))

    async def pending(self, user_id: UUID) -> ProfileRevisionRow | None:
        return next((r for u, r in self.s.revs if u == user_id and r.status == "proposed"), None)

    async def recent(self, user_id: UUID, limit: int) -> list[ProfileRevisionRow]:
        mine = [r for u, r in self.s.revs if u == user_id and r.status == "applied"]
        return list(reversed(mine))[:limit]

    async def refused(self, user_id: UUID, limit: int) -> list[ProfileRevisionRow]:
        mine = [r for u, r in self.s.revs if u == user_id]
        said_no = [r for r in mine if r.status == "dismissed" and r.decided_at is not None]
        return list(reversed(said_no))[:limit]

    async def memories(self, user_id: UUID, limit: int, min_salience: float) -> list[str]:
        if self.s.on_memories:
            self.s.on_memories()
        return self.s.memory_texts


class FakeStore:
    def __init__(self) -> None:
        self.profiles: dict[UUID, tuple[str, int, datetime]] = {}
        self.revs: list[tuple[UUID, ProfileRevisionRow]] = []
        self.memory_texts: list[str] = ["Sister Priya lives in Leeds"]
        self.race_on_proposal = False
        self.on_memories: Callable[[], None] | None = None

    @asynccontextmanager
    async def tx(self) -> AsyncGenerator[ProfileTx]:
        yield FakeTx(self)


class ScriptedGateway:
    def __init__(self) -> None:
        self.script: list[ProfileDraft | Exception] = []
        self.requests: list[LLMRequest] = []

    async def complete(self, req: LLMRequest) -> LLMResult:
        self.requests.append(req)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return LLMResult(item.model_dump_json(), item, "fake", "fake", "full", Usage(), 1)


class Env:
    def __init__(self) -> None:
        self.store = FakeStore()
        self.gw = ScriptedGateway()
        self.svc = ProfileService(self.store, cast(LLMGateway, self.gw), lambda: NOW)

    def proposals(self) -> list[ProfileRevisionRow]:
        return [r for _, r in self.store.revs if r.status == "proposed"]


@pytest.fixture
def env() -> Env:
    return Env()


def draft(md: str = "## About\n- x", changed: bool = True) -> ProfileDraft:
    return ProfileDraft(changed=changed, markdown=md, reason="added x")


async def test_get_with_no_profile_is_empty(env: Env) -> None:
    v = await env.svc.get(USER)
    assert (v.markdown, v.version, v.updated_at, v.proposal, v.revisions) == ("", 0, None, None, [])


async def test_first_save_at_version_zero_creates_version_one(env: Env) -> None:
    v = await env.svc.save(USER, "hello", 0)
    assert (v.markdown, v.version) == ("hello", 1)
    [rev] = v.revisions
    assert (rev.author, rev.status, rev.before, rev.after) == ("you", "applied", "", "hello")


async def test_save_conflicts_on_wrong_version(env: Env) -> None:
    await env.svc.save(USER, "a", 0)
    with pytest.raises(VersionConflict):
        await env.svc.save(USER, "b", 0)
    with pytest.raises(VersionConflict):
        await env.svc.save(uuid4(), "b", 3)  # no row, expected != 0
    assert (await env.svc.get(USER)).markdown == "a"


async def test_save_rejects_over_4000_chars_before_touching_the_store(env: Env) -> None:
    with pytest.raises(ValueError, match="longer"):
        await env.svc.save(USER, "x" * 4001, 0)
    assert env.store.revs == []


async def test_propose_without_memories_makes_no_llm_call(env: Env) -> None:
    env.store.memory_texts = []
    await env.svc.propose(USER)
    assert env.gw.requests == []
    assert env.proposals() == []


async def test_propose_creates_a_proposal_with_the_right_request(env: Env) -> None:
    await env.svc.save(USER, "mine", 0)
    env.gw.script = [draft("mine\n\n\n- more")]
    await env.svc.propose(USER)
    [req] = env.gw.requests
    assert (req.task, req.lane, req.temperature) == ("extract", Lane.INGEST, 0.0)
    assert req.response_model is ProfileDraft
    assert req.prompt_version == prompt_version("profile_propose")
    assert "<<<" in str(req.messages[1]["content"])
    assert "Priya" in str(req.messages[1]["content"])
    [p] = env.proposals()
    assert (p.author, p.before, p.after, p.reason) == (
        "budbyte",
        "mine",
        "mine\n\n- more",
        "added x",
    )


async def test_propose_changed_false_creates_nothing(env: Env) -> None:
    env.gw.script = [draft("whatever", changed=False)]
    await env.svc.propose(USER)
    assert env.proposals() == []


async def test_propose_identical_after_normalising_creates_nothing(env: Env) -> None:
    await env.svc.save(USER, "a\n\nb", 0)
    env.gw.script = [draft("  a\n\n\n\nb \n")]
    await env.svc.propose(USER)
    assert env.proposals() == []


async def test_new_proposal_dismisses_the_old_one(env: Env) -> None:
    env.gw.script = [draft("one"), draft("two")]
    await env.svc.propose(USER)
    await env.svc.propose(USER)
    [p] = env.proposals()
    assert p.after == "two"
    statuses = [r.status for _, r in env.store.revs]
    assert statuses == ["dismissed", "proposed"]


@pytest.mark.parametrize(
    "exc", [QuotaExhausted("small"), AllProvidersFailed([])], ids=["quota", "all_failed"]
)
async def test_propose_swallows_llm_unavailability(env: Env, exc: Exception) -> None:
    env.gw.script = [exc]
    await env.svc.propose(USER)
    assert env.proposals() == []


async def test_propose_swallows_unparseable_output(env: Env) -> None:
    class BadGateway:
        async def complete(self, req: LLMRequest) -> LLMResult:
            return LLMResult("not json", None, "f", "f", "full", Usage(), 1)

    svc = ProfileService(env.store, cast(LLMGateway, BadGateway()), lambda: NOW)
    await svc.propose(USER)
    assert env.proposals() == []


async def test_apply_writes_the_profile_and_marks_applied(env: Env) -> None:
    env.gw.script = [draft("new")]
    await env.svc.propose(USER)
    [p] = env.proposals()
    v = await env.svc.apply(USER, p.id)
    assert (v.markdown, v.version, v.proposal) == ("new", 1, None)
    assert v.revisions[0].status == "applied"
    assert v.revisions[0].decided_at == NOW


async def test_apply_when_stale_dismisses_and_raises(env: Env) -> None:
    env.gw.script = [draft("new")]
    await env.svc.propose(USER)
    [p] = env.proposals()
    env.store.profiles[USER] = ("user edit", 1, NOW)  # moved on; proposal.before was ""
    with pytest.raises(StaleProposal):
        await env.svc.apply(USER, p.id)
    assert env.proposals() == []  # the dismissal persisted
    assert (await env.svc.get(USER)).markdown == "user edit"


async def test_saving_an_edit_drops_the_suggestion_made_for_the_old_text(env: Env) -> None:
    env.gw.script = [draft("new")]
    await env.svc.propose(USER)
    view = await env.svc.save(USER, "edit", 0)
    assert view.proposal is None  # adding it could only fail
    assert env.proposals() == []
    # They never said no to it, so the same thing may be suggested again.
    env.gw.script = [draft("edit\n- new")]
    await env.svc.propose(USER)
    assert len(env.proposals()) == 1


async def test_saving_without_a_change_keeps_the_suggestion(env: Env) -> None:
    await env.svc.save(USER, "same", 0)
    env.gw.script = [draft("same\n- new")]
    await env.svc.propose(USER)
    view = await env.svc.save(USER, "same", 1)
    assert view.proposal is not None
    assert (await env.svc.apply(USER, view.proposal.id)).markdown == "same\n- new"


async def test_cross_user_and_non_pending_revisions_are_not_found(env: Env) -> None:
    env.gw.script = [draft("new")]
    await env.svc.propose(USER)
    [p] = env.proposals()
    with pytest.raises(ProposalNotFound):
        await env.svc.apply(uuid4(), p.id)
    with pytest.raises(ProposalNotFound):
        await env.svc.dismiss(uuid4(), p.id)
    with pytest.raises(ProposalNotFound):
        await env.svc.apply(USER, uuid4())
    await env.svc.dismiss(USER, p.id)
    with pytest.raises(ProposalNotFound):
        await env.svc.apply(USER, p.id)  # already decided
    with pytest.raises(ProposalNotFound):
        await env.svc.dismiss(USER, p.id)


async def test_get_returns_last_ten_revisions_newest_first(env: Env) -> None:
    for i in range(12):
        await env.svc.save(USER, f"v{i}", i)
    v = await env.svc.get(USER)
    assert len(v.revisions) == 10
    assert v.revisions[0].after == "v11"


def test_prompt_is_complete_and_short() -> None:
    p = load_prompt("profile_propose")
    for h in ("## About", "## People", "## Preferences", "## Routines", "4000", "Example"):
        assert h in p


def test_draft_may_be_as_long_as_the_profile_limit() -> None:
    from budbyte_api.memory.profile import MAX_MARKDOWN

    assert ProfileDraft(changed=True, markdown="x" * MAX_MARKDOWN, reason="r").markdown
    with pytest.raises(ValueError, match="at most 4000"):
        ProfileDraft(changed=True, markdown="x" * (MAX_MARKDOWN + 1), reason="r")
    assert "2000" not in load_prompt("profile_propose")


@pytest.mark.parametrize(("size", "skipped"), [(3800, False), (3801, True), (4000, True)])
async def test_propose_skips_when_the_profile_is_at_or_near_the_limit(
    env: Env, size: int, skipped: bool
) -> None:
    await env.svc.save(USER, "x" * size, 0)
    env.gw.script = [draft("y" * size)]
    await env.svc.propose(USER)
    assert (env.gw.requests == []) is skipped


async def test_propose_losing_the_insert_race_returns_normally(env: Env) -> None:
    env.store.race_on_proposal = True
    env.gw.script = [draft("new")]
    await env.svc.propose(USER)
    assert env.proposals() == []


async def test_propose_skips_when_the_profile_changed_during_the_llm_call(env: Env) -> None:
    class EditingGateway(ScriptedGateway):
        async def complete(self, req: LLMRequest) -> LLMResult:
            env.store.profiles[USER] = ("edited", 1, NOW)  # the user saves mid-call
            return await super().complete(req)

    gw = EditingGateway()
    gw.script = [draft("new")]
    svc = ProfileService(env.store, cast(LLMGateway, gw), lambda: NOW)
    await svc.propose(USER)
    assert env.proposals() == []


async def test_propose_never_proposes_wiping_a_profile(env: Env) -> None:
    await env.svc.save(USER, "keep me", 0)
    env.gw.script = [draft("  \n\n ")]
    await env.svc.propose(USER)
    assert env.proposals() == []


# --- room for the answer, and suggestions they already said no to -------------------------------


@pytest.mark.parametrize(
    ("size", "tokens"), [(0, 900), (88, 900), (1000, 900), (2500, 1950), (MAX_MARKDOWN, 3000)]
)
def test_a_long_profile_gets_room_to_be_written_back(size: int, tokens: int) -> None:
    assert propose_request("x" * size, ["a fact"]).max_tokens == tokens


BASE = "## About\n- Designer"
PRIYA = f"{BASE}\n\n## People\n- Priya is my sister and lives in Leeds"


async def _refuse(env: Env, after: str) -> None:
    env.gw.script = [draft(after)]
    await env.svc.propose(USER)
    [p] = env.proposals()
    await env.svc.dismiss(USER, p.id)


async def test_a_dismissed_suggestion_does_not_come_back(env: Env) -> None:
    await env.svc.save(USER, BASE, 0)
    await _refuse(env, PRIYA)
    env.gw.script = [draft(PRIYA)]
    await env.svc.propose(USER)
    assert env.proposals() == []


async def test_nor_when_it_is_worded_a_little_differently(env: Env) -> None:
    await env.svc.save(USER, BASE, 0)
    await _refuse(env, PRIYA)
    env.gw.script = [draft(f"{BASE}\n\n## People\n- My sister Priya lives in Leeds")]
    await env.svc.propose(USER)
    assert env.proposals() == []


async def test_a_suggestion_with_something_new_comes_without_the_dismissed_part(env: Env) -> None:
    await env.svc.save(USER, BASE, 0)
    await _refuse(env, PRIYA)
    env.gw.script = [draft(f"{PRIYA}\n- Sam is my accountant")]
    await env.svc.propose(USER)
    [p] = env.proposals()
    assert p.after == f"{BASE}\n\n## People\n- Sam is my accountant"


async def test_a_suggestion_the_app_replaced_was_not_dismissed_by_them(env: Env) -> None:
    await env.svc.save(USER, BASE, 0)
    env.gw.script = [draft(PRIYA), draft(f"{BASE}\n- Likes tea"), draft(PRIYA)]
    for _ in range(3):
        await env.svc.propose(USER)
    [p] = env.proposals()
    assert p.after == PRIYA


def refused(before: str, after: str) -> ProfileRevisionRow:
    return ProfileRevisionRow(uuid4(), "budbyte", "dismissed", "", before, after, NOW, NOW)


@pytest.mark.parametrize(
    ("said_no_to", "now_suggested"),
    [
        ("- Lives in Leeds", "- Lives in York"),  # another place
        ("- Runs 5 km on Mondays", "- Runs 5 km on Fridays"),  # another day
        ("- PIN is 1234", "- PIN is 5678"),
        ("- Does not like green tea", "- Likes green tea"),  # the opposite
        ("- Likes tea", "- Has two cats and a dog"),
        ("- Prefers long replies with bullet points", "- Prefers short replies with bullet points"),
    ],
)
def test_a_different_fact_is_not_the_dismissed_one(said_no_to: str, now_suggested: str) -> None:
    after = f"{BASE}\n{now_suggested}"
    assert drop_refused(BASE, after, [refused(BASE, f"{BASE}\n{said_no_to}")]) == after


def test_a_dismissed_rewording_leaves_the_old_line() -> None:
    before = "- Lives in Leeds\n- Likes tea"
    after = "- Lives in York\n- Likes tea"
    assert drop_refused(before, after, [refused(before, after)]) == before
    # Taking the line out altogether is a new suggestion.
    assert drop_refused(before, "- Likes tea", [refused(before, after)]) == "- Likes tea"


def test_nothing_dismissed_changes_nothing() -> None:
    assert drop_refused(BASE, PRIYA, []) == PRIYA


async def test_a_suggestion_adds_no_link_the_user_never_wrote(env: Env) -> None:
    mine = "## About\n- **Designer**, see https://mia.example"
    await env.svc.save(USER, mine, 0)
    env.store.memory_texts = ["Shop is at shop.example"]
    env.gw.script = [
        ProfileDraft(
            changed=True,
            markdown=f"{mine}\n- Has a shop: shop.example\n- Reads http://evil.example/x",
            reason="From evil.example",
        )
    ]
    await env.svc.propose(USER)
    [p] = env.proposals()
    assert p.after == f"{mine}\n- Has a shop: shop.example\n- Reads that link"
    assert p.reason == "From that link"
