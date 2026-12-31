from __future__ import annotations

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert

from budbyte_api.db_types import Vector
from budbyte_api.models import Base, Identity, ProviderKey, UsageDaily

NOT_PER_USER = {"users", "magic_links"}


def test_every_per_user_table_cascades_from_users() -> None:
    checked = 0
    for name, table in Base.metadata.tables.items():
        if name in NOT_PER_USER:
            continue
        assert "user_id" in table.c, name
        fks = [fk for fk in table.c.user_id.foreign_keys if fk.column.table.name == "users"]
        assert len(fks) == 1, name
        assert fks[0].column.name == "id"
        assert fks[0].ondelete == "CASCADE", name
        checked += 1
    assert checked == 14


def test_expected_tables_exist() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "identities",
        "sessions",
        "magic_links",
        "provider_keys",
        "usage_daily",
        "memories",
        "profiles",
        "profile_revisions",
        "episodes",
        "commitments",
        "nudge_settings",
        "activity",
        "devices",
        "desktop_actions",
        "desktop_grants",
    }


def _unique_sets(table_name: str) -> set[frozenset[str]]:
    table = Base.metadata.tables[table_name]
    sets = {
        frozenset(c.name for c in con.columns)
        for con in table.constraints
        if isinstance(con, UniqueConstraint)
    }
    sets |= {frozenset([c.name]) for c in table.c if c.unique}
    return sets


def test_unique_constraints() -> None:
    assert frozenset({"kind", "subject"}) in _unique_sets("identities")
    assert frozenset({"user_id", "provider"}) in _unique_sets("provider_keys")
    assert frozenset({"token_hash"}) in _unique_sets("sessions")
    assert frozenset({"token_hash"}) in _unique_sets("magic_links")


def test_usage_daily_primary_key() -> None:
    pk = {c.name for c in Base.metadata.tables["usage_daily"].primary_key.columns}
    assert pk == {"user_id", "day", "provider", "model"}


def test_identity_kind_is_checked() -> None:
    checks = [
        str(c.sqltext)
        for c in Base.metadata.tables["identities"].constraints
        if isinstance(c, CheckConstraint)
    ]
    assert any("telegram" in t and "email" in t for t in checks)


def test_on_conflict_statements_compile_for_postgres() -> None:
    d = postgresql.dialect()
    ident = (
        pg_insert(Identity)
        .values(kind="telegram", subject="1")
        .on_conflict_do_nothing(index_elements=[Identity.kind, Identity.subject])
    )
    assert "ON CONFLICT (kind, subject) DO NOTHING" in str(ident.compile(dialect=d))

    pk = pg_insert(ProviderKey).values(provider="groq", ciphertext="c", last4="1234")
    pk = pk.on_conflict_do_update(
        index_elements=[ProviderKey.user_id, ProviderKey.provider],
        set_={"ciphertext": pk.excluded.ciphertext},
    )
    assert "ON CONFLICT (user_id, provider) DO UPDATE" in str(pk.compile(dialect=d))

    us = pg_insert(UsageDaily).values(provider="groq", model="m", calls=1)
    us = us.on_conflict_do_update(
        index_elements=[UsageDaily.user_id, UsageDaily.day, UsageDaily.provider, UsageDaily.model],
        set_={"calls": UsageDaily.calls + 1},
    )
    sql = str(us.compile(dialect=d))
    assert "ON CONFLICT (user_id, day, provider, model) DO UPDATE" in sql
    assert "usage_daily.calls + " in sql


def _checks(table_name: str) -> str:
    return " | ".join(
        str(c.sqltext)
        for c in Base.metadata.tables[table_name].constraints
        if isinstance(c, CheckConstraint)
    )


def test_memory_check_constraints() -> None:
    sql = _checks("memories")
    for needle in ("fact", "routine", "telegram", "desktop", "untrusted", "char_length(content)"):
        assert needle in sql, needle
    assert "salience" in sql


def test_memory_embedding_is_384_dim_vector() -> None:
    col = Base.metadata.tables["memories"].c.embedding
    assert isinstance(col.type, Vector)
    assert col.type.dims == 384
    assert col.nullable
    assert "tsv" not in Base.metadata.tables["memories"].c


def test_profile_and_episode_checks() -> None:
    assert "4000" in _checks("profiles")
    assert "proposed" in _checks("profile_revisions")
    assert "budbyte" in _checks("profile_revisions")
    assert "closed" in _checks("episodes")


def test_partial_unique_indexes_exist() -> None:
    def idx(table: str) -> dict[str, bool]:
        return {i.name: bool(i.unique) for i in Base.metadata.tables[table].indexes if i.name}

    assert idx("memories")["uq_memories_user_hash"] is True
    assert idx("profile_revisions")["uq_profile_one_proposal"] is True
    assert idx("episodes")["uq_episodes_one_open"] is True
