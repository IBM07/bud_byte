from __future__ import annotations

from pathlib import Path

import pytest

from budbyte_daemon.config import Config, SettingError, add_app, add_folder, add_site, remove


def test_a_folder_is_added_once(tmp_path: Path) -> None:
    config = add_folder(Config(), tmp_path)
    assert add_folder(config, tmp_path).folders == [tmp_path]


def test_an_app_is_called_after_its_program(tmp_path: Path) -> None:
    program = tmp_path / "Spotify.exe"
    assert add_app(Config(), program).apps == {"Spotify": program}


def test_only_a_program_can_be_an_app(tmp_path: Path) -> None:
    with pytest.raises(SettingError, match=r"\.exe"):
        add_app(Config(), tmp_path / "run.bat")


@pytest.mark.parametrize(
    ("typed", "name", "url"),
    [
        ("youtube.com", "youtube.com", "https://youtube.com"),
        ("https://www.youtube.com/feed", "youtube.com", "https://www.youtube.com/feed"),
        ("  Meet.Google.com ", "meet.google.com", "https://Meet.Google.com"),
    ],
)
def test_a_site_can_be_typed_the_short_way(typed: str, name: str, url: str) -> None:
    assert add_site(Config(), typed).sites == {name: url}


@pytest.mark.parametrize(
    "typed", ["", "http://bank.com", "file:///c:/x.exe", "a b", "javascript:1", "https://[x.com"]
)
def test_what_is_not_a_safe_site_is_refused(typed: str) -> None:
    with pytest.raises(SettingError):
        add_site(Config(), typed)


def test_two_pages_of_one_site_both_stay() -> None:
    config = add_site(add_site(Config(), "docs.com/a"), "docs.com/b")
    assert config.sites == {"docs.com": "https://docs.com/a", "docs.com (2)": "https://docs.com/b"}


def test_removing(tmp_path: Path) -> None:
    config = add_site(add_folder(Config(), tmp_path), "docs.com")
    assert remove(config, "sites", "docs.com").sites == {}
    assert remove(config, "folders", str(tmp_path)).folders == []
