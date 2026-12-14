import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import release_comments as rc

REPO = "owner/repo"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    def git(*args: str) -> None:
        config = [
            "-c",
            "user.name=T",
            "-c",
            "user.email=t@e.x",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
        ]
        subprocess.run(["git", *config, *args], cwd=tmp_path, check=True, capture_output=True)  # noqa: S603, S607

    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "feat: first (#1)")
    git("tag", "v1.0.0")
    git("commit", "-q", "--allow-empty", "-m", "fix: second (#2)")
    git("commit", "-q", "--allow-empty", "-m", "fix: direct push")
    git("commit", "-q", "--allow-empty", "-m", "chore(deps): bump (#4)")
    git("tag", "v1.1.0")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    return tmp_path


class FakeGitHub:
    """Stands in for `gh`: #2 closes #3, #4 is Renovate's, every commit is part of the pull request #5."""

    def __init__(self) -> None:
        self.posted: list[tuple[int, str]] = []
        self.comments: dict[int, str] = {}

    def __call__(self, *args: str) -> str | None:
        endpoint = args[1] if args[0] == "api" else ""
        if args[0] == "pr":
            return json.dumps({"closingIssuesReferences": [{"number": 3}] if args[2] == "2" else []})
        if endpoint == "--paginate":
            return self.comments.get(int(args[2].split("/")[4]), "")
        if endpoint.endswith("/pulls"):
            return "5"
        if "/comments" in endpoint:
            number = int(endpoint.split("/")[4])
            self.posted.append((number, args[args.index("-f") + 1]))
            return "{}"
        number = int(endpoint.rsplit("/", 1)[1])
        users = {4: {"type": "Bot", "login": "renovate[bot]"}, 99: None}
        user = users.get(number, {"type": "User", "login": "someone"})
        return json.dumps(user) if user else None


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(rc, "gh", fake)
    monkeypatch.delenv("SKIP_BOTS", raising=False)
    monkeypatch.delenv("DRY_RUN", raising=False)
    monkeypatch.delenv("MESSAGE", raising=False)
    return fake


def test_previous_tag_skips_prereleases_for_stable(repo: Path) -> None:
    subprocess.run(["git", "-c", "tag.gpgsign=false", "tag", "v1.1.0-rc.1"], cwd=repo, check=True)  # noqa: S607
    assert rc.previous_tag("v1.1.0") == "v1.0.0"
    assert rc.previous_tag("v1.1.0-rc.1") == "v1.0.0"


def test_finds_references_pull_requests_and_closed_issues(repo: Path, github: FakeGitHub) -> None:
    assert rc.find_numbers(REPO, "v1.0.0", "v1.1.0") == {2, 3, 4, 5}


def test_comments_and_skips_bots(repo: Path, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["release_comments.py", "v1.1.0"])
    rc.main()
    assert [n for n, _ in github.posted] == [2, 3, 5]  # #4 was opened by a bot
    body = github.posted[0][1]
    assert f"body=:tada: This has been released in [v1.1.0](https://github.com/{REPO}/releases/tag/v1.1.0)." in body
    assert rc.marker("v1.1.0") in body


def test_custom_message_and_bots_allowed(repo: Path, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["release_comments.py", "v1.1.0"])
    monkeypatch.setenv("SKIP_BOTS", "false")
    monkeypatch.setenv("MESSAGE", "Shipped in {tag}: {url}")
    rc.main()
    assert [n for n, _ in github.posted] == [2, 3, 4, 5]
    assert f"Shipped in v1.1.0: https://github.com/{REPO}/releases/tag/v1.1.0" in github.posted[0][1]


def test_does_not_comment_twice(repo: Path, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["release_comments.py", "v1.1.0"])
    github.comments = {n: f"hello\n{rc.marker('v1.1.0')}" for n in (2, 3, 5)}
    rc.main()
    assert github.posted == []


def test_dry_run_comments_nothing(repo: Path, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["release_comments.py", "v1.1.0"])
    monkeypatch.setenv("DRY_RUN", "true")
    rc.main()
    assert github.posted == []


def test_rejects_non_semver_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["release_comments.py", "latest"])
    with pytest.raises(SystemExit):
        rc.main()
