#!/usr/bin/env python3
"""Comment on the issues and pull requests that went into a `vMAJOR.MINOR.PATCH` release.

Usage: release_comments.py <tag>

Settings come from the environment: GITHUB_REPOSITORY, MESSAGE ({tag} and {url} are replaced), SKIP_BOTS and DRY_RUN.
The issues and pull requests are found through the commits between the previous release and <tag>:
- every `#123` in a commit message (squash merges end in the number of their pull request)
- the pull requests a commit belongs to (for commits pushed directly or merged without a number)
- the issues those pull requests close
Fails if the tag isn't a SemVer tag.
"""

import json
import os
import re
import subprocess
import sys

SEMVER_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?$")
REFERENCE = re.compile(r"(?<![\w/])#(\d+)\b")
DEFAULT_MESSAGE = ":tada: This has been released in [{tag}]({url})."


def run(*cmd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603


def git(*args: str) -> str:
    return run("git", *args).stdout.strip()


def gh(*args: str) -> str | None:
    """The output of a `gh` call, None if it failed (e.g. for a number that isn't a pull request)."""
    result = run("gh", *args)
    return result.stdout.strip() if result.returncode == 0 else None


def previous_tag(tag: str) -> str:
    """The release before `tag`: the previous stable one for a stable release, any previous one for a prerelease."""
    prerelease = "-" in tag
    # Newest first, with `versionsort.suffix` making `v1.0.0-rc.1` sort before `v1.0.0`
    tags = git("-c", "versionsort.suffix=-", "tag", "--list", "v*", "--sort=-version:refname").splitlines()
    releases = [t for t in tags if SEMVER_TAG.match(t) and (prerelease or "-" not in t)]
    if tag in releases and releases.index(tag) + 1 < len(releases):
        return releases[releases.index(tag) + 1]
    # The first SemVer release: continue from the last older tag of any scheme (skipping prereleases), or from the
    # beginning when there is none
    return git("describe", "--tags", "--abbrev=0", "--exclude", "v*-*", f"{tag}^")


def find_numbers(repository: str, previous: str, tag: str) -> set[int]:
    """Numbers of the issues and pull requests mentioned in or connected to the commits of the release."""
    commit_range = f"{previous}..{tag}" if previous else tag
    numbers = {int(n) for n in REFERENCE.findall(git("log", commit_range, "--format=%B"))}

    for sha in git("rev-list", commit_range).splitlines():
        pulls = gh("api", f"repos/{repository}/commits/{sha}/pulls", "--jq", ".[].number")
        numbers |= {int(n) for n in (pulls or "").split()}

    for number in sorted(numbers):
        closing = gh("pr", "view", str(number), "--repo", repository, "--json", "closingIssuesReferences")
        if closing:
            numbers |= {issue["number"] for issue in json.loads(closing)["closingIssuesReferences"]}
    return numbers


def marker(tag: str) -> str:
    """Hidden in the comment, so running the action again for the same tag doesn't comment twice."""
    return f"<!-- release-comments:{tag} -->"


def comment(repository: str, number: int, tag: str, body: str, *, skip_bots: bool, dry_run: bool) -> bool:
    """Comment on an issue or pull request, False if it was skipped."""
    info = gh("api", f"repos/{repository}/issues/{number}", "--jq", "{type: .user.type, login: .user.login}")
    if info is None:
        print(f"#{number}: skipped, not found")  # noqa: T201
        return False
    author = json.loads(info)
    if skip_bots and author["type"] == "Bot":
        print(f"#{number}: skipped, opened by {author['login']}")  # noqa: T201
        return False

    existing = gh("api", "--paginate", f"repos/{repository}/issues/{number}/comments", "--jq", ".[].body")
    if marker(tag) in (existing or ""):
        print(f"#{number}: skipped, already commented for {tag}")  # noqa: T201
        return False

    if dry_run:
        print(f"#{number}: would comment")  # noqa: T201
        return True
    posted = gh("api", f"repos/{repository}/issues/{number}/comments", "-f", f"body={body}\n\n{marker(tag)}")
    print(f"#{number}: commented" if posted is not None else f"#{number}: failed to comment")  # noqa: T201
    return posted is not None


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tag = sys.argv[1]

    if not SEMVER_TAG.match(tag):
        sys.exit(f"{tag} is not a SemVer tag (expected vMAJOR.MINOR.PATCH, optionally with a -prerelease suffix)")
    repository = os.environ.get("GITHUB_REPOSITORY")
    if not repository:
        sys.exit("GITHUB_REPOSITORY is not set")

    skip_bots = os.environ.get("SKIP_BOTS", "true").lower() == "true"
    dry_run = os.environ.get("DRY_RUN", "false").lower() == "true"
    url = f"https://github.com/{repository}/releases/tag/{tag}"
    body = os.environ.get("MESSAGE") or DEFAULT_MESSAGE
    body = body.replace("{tag}", tag).replace("{url}", url)

    previous = previous_tag(tag)
    print(f"Looking for issues and pull requests from {previous or 'the beginning'} to {tag}...")  # noqa: T201
    numbers = sorted(find_numbers(repository, previous, tag))

    results = [comment(repository, n, tag, body, skip_bots=skip_bots, dry_run=dry_run) for n in numbers]
    print(f"{'Would comment' if dry_run else 'Commented'} on {sum(results)} of {len(numbers)} candidates")  # noqa: T201


if __name__ == "__main__":
    main()
