"""/profile API (spec 4.12). Fakes only: no database."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest

from budbyte_api.auth.deps import current_user
from tests.memory_api_env import Harness, harness


@pytest.fixture
async def h() -> AsyncIterator[Harness]:
    async with harness() as env:
        yield env


async def test_401_without_a_session(h: Harness) -> None:
    del h.app.dependency_overrides[current_user]
    rid = uuid4()
    for method, path in [
        ("GET", "/profile"),
        ("PUT", "/profile"),
        ("POST", f"/profile/proposals/{rid}/apply"),
        ("POST", f"/profile/proposals/{rid}/dismiss"),
    ]:
        r = await h.client.request(method, path, json={"markdown": "x", "version": 0})
        assert r.status_code == 401, (method, path)


async def test_bad_origin_is_403_on_mutations(h: Harness) -> None:
    rid = uuid4()
    bad = {"Origin": "https://evil.test"}
    for method, path in [
        ("PUT", "/profile"),
        ("POST", f"/profile/proposals/{rid}/apply"),
        ("POST", f"/profile/proposals/{rid}/dismiss"),
    ]:
        r = await h.client.request(method, path, json={"markdown": "x", "version": 0}, headers=bad)
        assert r.status_code == 403, (method, path)


async def test_get_empty_profile(h: Harness) -> None:
    r = await h.client.get("/profile")
    assert r.status_code == 200
    assert r.json() == {
        "markdown": "",
        "version": 0,
        "updated_at": None,
        "proposal": None,
        "revisions": [],
    }


async def test_put_saves_and_bumps_the_version(h: Harness) -> None:
    r = await h.client.put("/profile", json={"markdown": "# Me", "version": 0}, headers=h.hdr())
    assert r.status_code == 200
    assert r.json()["markdown"] == "# Me"
    assert r.json()["version"] == 1
    assert (await h.client.get("/profile")).json()["version"] == 1


async def test_put_conflict_is_409(h: Harness) -> None:
    await h.client.put("/profile", json={"markdown": "a", "version": 0}, headers=h.hdr())
    r = await h.client.put("/profile", json={"markdown": "b", "version": 0}, headers=h.hdr())
    assert r.status_code == 409
    assert r.json() == {"error": "version_conflict"}


async def test_put_validation(h: Harness) -> None:
    too_long = await h.client.put(
        "/profile", json={"markdown": "x" * 4001, "version": 0}, headers=h.hdr()
    )
    assert too_long.status_code == 422
    neg = await h.client.put("/profile", json={"markdown": "x", "version": -1}, headers=h.hdr())
    assert neg.status_code == 422
    missing = await h.client.put("/profile", json={"markdown": "x"}, headers=h.hdr())
    assert missing.status_code == 422


async def test_proposal_is_shown_and_can_be_applied(h: Harness) -> None:
    rid = h.memory.profiles.propose(h.user.id, "# Better")
    got = (await h.client.get("/profile")).json()
    assert got["proposal"]["id"] == str(rid)
    assert got["proposal"]["after"] == "# Better"
    r = await h.client.post(f"/profile/proposals/{rid}/apply", headers=h.hdr())
    assert r.status_code == 200
    assert r.json()["markdown"] == "# Better"
    assert r.json()["proposal"] is None


async def test_stale_proposal_is_409(h: Harness) -> None:
    rid = h.memory.profiles.propose(h.user.id)
    h.memory.profiles.stale.add(rid)
    r = await h.client.post(f"/profile/proposals/{rid}/apply", headers=h.hdr())
    assert r.status_code == 409
    assert r.json() == {"error": "stale_proposal"}


async def test_dismiss_is_204(h: Harness) -> None:
    rid = h.memory.profiles.propose(h.user.id)
    r = await h.client.post(f"/profile/proposals/{rid}/dismiss", headers=h.hdr())
    assert r.status_code == 204
    assert (await h.client.get("/profile")).json()["proposal"] is None


async def test_cross_user_and_unknown_proposals_are_404(h: Harness) -> None:
    theirs = h.memory.profiles.propose(h.other.id)
    for action in ("apply", "dismiss"):
        r = await h.client.post(f"/profile/proposals/{theirs}/{action}", headers=h.hdr())
        assert r.status_code == 404, action
        r = await h.client.post(f"/profile/proposals/{uuid4()}/{action}", headers=h.hdr())
        assert r.status_code == 404, action
    assert theirs in h.memory.profiles.proposals[h.other.id]
    assert h.memory.profiles.applied == []


async def test_profile_mutations_share_the_memory_rate_limit(h: Harness) -> None:
    for _ in range(60):
        await h.client.post("/memories", json={"content": "x", "kind": "fact"}, headers=h.hdr())
    r = await h.client.put("/profile", json={"markdown": "x", "version": 0}, headers=h.hdr())
    assert r.status_code == 429
    rid = h.memory.profiles.propose(h.user.id)
    r = await h.client.post(f"/profile/proposals/{rid}/dismiss", headers=h.hdr())
    assert r.status_code == 429


async def test_apply_version_conflict_is_409(h: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    from budbyte_api.memory.profile import VersionConflict

    rid = h.memory.profiles.propose(h.user.id)

    async def conflict(_user: UUID, _rev: UUID) -> None:
        raise VersionConflict

    monkeypatch.setattr(h.memory.profiles, "apply", conflict)
    r = await h.client.post(f"/profile/proposals/{rid}/apply", headers=h.hdr())
    assert r.status_code == 409
    assert r.json() == {"error": "version_conflict"}
