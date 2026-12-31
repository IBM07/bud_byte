"""What this PC allows. These rules hold even if the server is hacked."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from budbyte_daemon.config import Config, ConfigStore, folder_names
from budbyte_daemon.policy import Allowed, Denied, Policy, inside, looks_secret
from budbyte_protocol.actions import (
    FindFile,
    Lock,
    Media,
    OpenApp,
    OpenFolder,
    OpenSite,
    Status,
    Volume,
)


def _exe(folder: Path, name: str = "app.exe") -> Path:
    path = folder / name
    path.write_bytes(b"MZ")
    return path


def test_with_empty_lists_only_harmless_things_run() -> None:
    policy = Policy(Config())
    for action in (Status(), Lock(), Volume(op="mute"), Media(op="next")):
        assert isinstance(policy.check(action), Allowed), action
    for action in (
        FindFile(query="a"),
        OpenApp(name="Spotify"),
        OpenFolder(name="Downloads"),
        OpenSite(name="BudByte"),
    ):
        assert policy.check(action) == Denied("not_allowed"), action


def test_only_listed_names_open(tmp_path: Path) -> None:
    app = _exe(tmp_path)
    policy = Policy(
        Config(folders=[tmp_path], apps={"चालान": app}, sites={"BudByte": "https://budbyte.app/x"})
    )
    assert policy.check(OpenApp(name="चालान")) == Allowed(app)
    assert policy.check(OpenSite(name="budbyte")) == Allowed("https://budbyte.app/x")
    assert policy.check(OpenFolder(name=tmp_path.name)) == Allowed(tmp_path.resolve())
    for name in (str(app)[-90:], "Word", "https://budbyte.app/x", ".."):
        assert policy.check(OpenApp(name=name)) == Denied("not_allowed")
        assert policy.check(OpenSite(name=name)) == Denied("not_allowed")
        assert policy.check(OpenFolder(name=name)) == Denied("not_allowed")


def test_something_that_is_gone_is_not_found(tmp_path: Path) -> None:
    config = Config(folders=[tmp_path / "old"], apps={"App": tmp_path / "gone.exe"})
    assert Policy(config).check(OpenApp(name="App")) == Denied("not_found")
    assert Policy(config).check(OpenFolder(name="old")) == Denied("not_found")


@pytest.mark.parametrize(
    "url", ["http://a.com", "file:///c:/x", "javascript:alert(1)", "https://", "ms-settings:", "a"]
)
def test_sites_must_be_https(url: str) -> None:
    with pytest.raises(ValidationError):
        Config(sites={"x": url})


@pytest.mark.parametrize("name", ["run.bat", "x.ps1", "y.cmd", "z.lnk", "plain"])
def test_apps_are_programs_not_scripts(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValidationError):
        Config(apps={"x": tmp_path / name})


def test_inside_follows_the_real_path(tmp_path: Path) -> None:
    home, out = tmp_path / "home", tmp_path / "home-secret"
    home.mkdir()
    out.mkdir()
    (home / "a.txt").write_text("a")
    (out / "b.txt").write_text("b")
    assert inside(home / "a.txt", [home])
    assert not inside(out / "b.txt", [home])  # only the start of the name is the same
    assert not inside(home / ".." / "home-secret" / "b.txt", [home])
    assert not inside(home / "missing.txt", [home])
    assert not inside(home / "a.txt", [])


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows thing")
def test_a_junction_does_not_lead_out(tmp_path: Path) -> None:
    home, out = tmp_path / "home", tmp_path / "out"
    home.mkdir()
    out.mkdir()
    (out / "b.txt").write_text("b")
    subprocess.run(  # noqa: S603
        ["cmd", "/c", "mklink", "/J", str(home / "link"), str(out)],  # noqa: S607
        check=True,
        capture_output=True,
    )
    assert (home / "link" / "b.txt").exists()
    assert not inside(home / "link" / "b.txt", [home])


def test_a_symlink_does_not_lead_out(tmp_path: Path) -> None:
    home, out = tmp_path / "home", tmp_path / "out.txt"
    home.mkdir()
    out.write_text("x")
    try:
        os.symlink(out, home / "link.txt")
    except OSError:
        pytest.skip("Windows allows symlinks only in developer mode")
    assert not inside(home / "link.txt", [home])


@pytest.mark.parametrize(
    "path",
    [
        ".env", ".env.prod", "server.PEM", "id_rsa", "id_ed25519.pub", "x.pfx", "vault.kdbx",
        ".ssh/config", "Chrome/User Data/Default/History", "Firefox/Profiles/a.default/x.txt",
        ".git/config", ".aws/credentials", "Login Data", "wallet.dat", "private.key",
    ],
)  # fmt: skip
def test_secret_looking_files(path: str) -> None:
    assert looks_secret(Path("C:/Users/x") / path)


@pytest.mark.parametrize("path", ["invoice.pdf", "keynote.pptx", "environment.txt", "Data/a.csv"])
def test_ordinary_files(path: str) -> None:
    assert not looks_secret(Path("C:/Users/x") / path)


def test_folders_with_the_same_name_stay_apart() -> None:
    names = folder_names([Path("C:/a/Docs"), Path("D:/b/docs"), Path("E:/")])
    assert list(names) == ["Docs", "docs (2)", "E:"] or sys.platform != "win32"


def test_settings_survive_a_restart(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    assert store.load() == Config()
    config = Config(folders=[tmp_path], sites={"फ़ाइल": "https://a.com"}, paused=True)
    store.save(config)
    assert ConfigStore(tmp_path).load() == config


@pytest.mark.parametrize("broken", ["", "{", '{"sites": {"x": "http://a.com"}}', '{"new": 1}'])
def test_broken_settings_allow_nothing(tmp_path: Path, broken: str) -> None:
    (tmp_path / "config.json").write_text(broken)
    assert ConfigStore(tmp_path).load() == Config(paused=True)
    assert (tmp_path / "config.broken.json").read_text() == broken
