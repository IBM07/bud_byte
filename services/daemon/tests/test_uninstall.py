from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from budbyte_daemon.config import Config, ConfigStore
from budbyte_daemon.keys import MemoryKeys
from budbyte_daemon.pairing import Identity, IdentityStore
from budbyte_daemon.uninstall import forget
from budbyte_protocol.signing import public_key_to_text


def _paired(folder: Path, keys: MemoryKeys) -> Identity:
    key = Ed25519PrivateKey.generate()
    identity = Identity(
        device_id=uuid4(),
        server="https://api.test",
        server_key=public_key_to_text(key.public_key()),
        owner="Sam",
    )
    keys.save(identity.device_id, key)
    IdentityStore(folder).save(identity)
    ConfigStore(folder).save(Config())
    return identity


def test_forgetting_removes_the_key_and_everything_we_wrote(tmp_path: Path) -> None:
    folder, keys = tmp_path / "BudByte", MemoryKeys()
    identity = _paired(folder, keys)
    (folder / "budbyte.log.1").write_text("old")
    forget(folder, keys)
    assert keys.load(identity.device_id) is None
    assert not folder.exists()


def test_forgetting_leaves_files_that_are_not_ours(tmp_path: Path) -> None:
    _paired(tmp_path, MemoryKeys())
    (tmp_path / "holiday.jpg").write_text("mine")
    forget(tmp_path, MemoryKeys())
    assert [f.name for f in tmp_path.iterdir()] == ["holiday.jpg"]


def test_forgetting_a_pc_that_was_never_paired(tmp_path: Path) -> None:
    forget(tmp_path / "BudByte", MemoryKeys())
