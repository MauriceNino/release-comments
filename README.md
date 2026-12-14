# release-comments

A GitHub Action that comments on the issues and pull requests that went into a release, so everyone knows which version to update to.

It looks at the commits between the previous release and the tag, using the same rules as [release-notes](https://github.com/MauriceNino/release-notes) (a stable release is compared with the previous stable release, a prerelease such as `v1.2.0-rc.1` with the previous release of any kind). It comments on:

- every `#123` in a commit message (squash merges end in the number of their pull request)
- the pull requests the commits belong to (for commits pushed directly)
- the issues those pull requests close

Issues and pull requests opened by bots (e.g. Renovate) are skipped. Every comment carries a hidden marker, so running the action again for the same tag never comments twice. It needs only Python 3 and the `gh` CLI, both of which are on GitHub-hosted runners.

## Usage

The action needs the full history and the tags, so check out with `fetch-depth: 0`:

```yaml
on:
  push:
    tags: ["v*"]

jobs:
  release:
    runs-on: ubuntu-latest
    permissions:
      contents: write
      issues: write
      pull-requests: write
    steps:
      - uses: actions/checkout@v5
        with:
          fetch-depth: 0

      # ... create the GitHub Release, so the link in the comment works

      - uses: MauriceNino/release-comments@v1
```

| Input       | Default                                              | Description                                                                          |
| ----------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------ |
| `tag`       | `github.ref_name`                                    | The SemVer tag to comment for. The step fails for anything else.                     |
| `token`     | `github.token`                                       | Token to read and comment on issues and pull requests.                               |
| `message`   | `:tada: This has been released in [{tag}]({url}).`   | The comment, where `{tag}` is the tag and `{url}` the link to the GitHub release.    |
| `skip-bots` | `true`                                               | Don't comment on issues and pull requests opened by a bot.                           |
| `dry-run`   | `false`                                              | Only print what would be commented on.                                               |

## Development

```sh
uv run ruff format . && uv run ruff check . && uv run pyright && uv run pytest
```
