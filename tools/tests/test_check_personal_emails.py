"""The repo is public: personal email addresses must never be committed.

Fixture addresses are assembled at runtime so this file passes the very scan it tests.
"""

import subprocess
from pathlib import Path

import pytest

from tools.check_personal_emails import find_personal_emails, main


def _email(local: str, domain: str) -> str:
    return local + "@" + domain


def test_flags_a_personal_address() -> None:
    addr = _email("jane.doe42", "gmail.com")
    assert find_personal_emails(f"Account: {addr} (signed up with GitHub)") == [addr]


def test_flags_every_common_provider() -> None:
    domains = ["hotmail.com", "outlook.com", "yahoo.co.in", "icloud.com", "proton.me", "gmx.de"]
    text = " ".join(_email("a.person", d) for d in domains)
    assert len(find_personal_emails(text)) == len(domains)


def test_allows_obvious_placeholders() -> None:
    text = f"From: {_email('someone', 'gmail.com')}; {_email('user', 'gmail.com')}; you@example.com"
    assert find_personal_emails(text) == []


def test_a_real_looking_name_is_not_a_placeholder() -> None:
    addr = _email("john", "gmail.com")
    assert find_personal_emails(addr) == [addr]


def test_ignores_project_and_bot_addresses() -> None:
    text = "Co-Authored-By: Claude <noreply@anthropic.com>; mehmet@upstash.com; ops@budbyte.app"
    assert find_personal_emails(text) == []


def test_main_fails_on_a_hit(tmp_path: Path) -> None:
    bad = tmp_path / "notes.md"
    bad.write_text(f"login: {_email('real.person', 'gmail.com')}\n", encoding="utf-8")
    good = tmp_path / "ok.md"
    good.write_text("nothing personal here\n", encoding="utf-8")
    assert main([str(bad), str(good)]) == 1
    assert main([str(good)]) == 0


def test_main_skips_binary_files(tmp_path: Path) -> None:
    blob = tmp_path / "logo.png"
    blob.write_bytes(b"\x89PNG\x00\xff" + _email("real.person", "gmail.com").encode())
    assert main([str(blob)]) == 0


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)  # noqa: S603, S607


def test_default_scan_covers_new_unstaged_files_and_odd_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "clean.md").write_text("fine\n", encoding="utf-8")
    _git(tmp_path, "add", "clean.md")
    # git quotes non-ASCII names in plain `ls-files` output; -z must keep them verbatim.
    odd = tmp_path / "nōtes.md"
    odd.write_text(_email("real.person", "gmail.com"), encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored.md\n", encoding="utf-8")
    (tmp_path / "ignored.md").write_text(_email("other.person", "gmail.com"), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main() == 1  # the new, never-staged file is caught
    odd.unlink()
    assert main() == 0  # gitignored files are skipped
