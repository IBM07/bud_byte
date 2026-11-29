"""The repo is public: personal email addresses must never be committed."""

from pathlib import Path

from tools.check_personal_emails import find_personal_emails, main


def test_flags_a_personal_address() -> None:
    hits = find_personal_emails("Account: jane.doe42@gmail.com (signed up with GitHub)")
    assert hits == ["jane.doe42@gmail.com"]


def test_flags_every_common_provider() -> None:
    text = "a.b@hotmail.com c@outlook.com d@yahoo.co.in e@icloud.com f@proton.me g@googlemail.com"
    assert len(find_personal_emails(text)) == 6


def test_allows_obvious_examples() -> None:
    text = 'Sending "From: someone@gmail.com" fails DMARC; also you@example.com, user@gmail.com'
    assert find_personal_emails(text) == []


def test_ignores_project_and_bot_addresses() -> None:
    text = "Co-Authored-By: Claude <noreply@anthropic.com>; mehmet@upstash.com; ops@budbyte.app"
    assert find_personal_emails(text) == []


def test_main_fails_on_a_hit(tmp_path: Path) -> None:
    bad = tmp_path / "notes.md"
    bad.write_text("login: real.person@gmail.com\n", encoding="utf-8")
    good = tmp_path / "ok.md"
    good.write_text("nothing personal here\n", encoding="utf-8")
    assert main([str(bad), str(good)]) == 1
    assert main([str(good)]) == 0


def test_main_skips_binary_files(tmp_path: Path) -> None:
    blob = tmp_path / "logo.png"
    blob.write_bytes(b"\x89PNG\x00\xffreal.person@gmail.com")
    assert main([str(blob)]) == 0
