# Luma Git, GitHub and release plan

This plan covers how code reaches `main` and how releases are built and published. Product work lives in PLAN.md. Feature phases (phase 4 onward) wait until this plan is carried out.

Status: **v0.8.0 published** (2026-12-23): https://github.com/akshayshah18193/luma/releases/tag/v0.8.0. Steps 1, 2, 4, 5, 7, 8 and 9 are done. Still open: steps 3 and 6 (repository settings and the `protect-main` ruleset), because the GitHub CLI is not signed in. Until then nothing technically stops a red pull request being merged.

What happened (2026-12-23):
- The user opened and merged PR #1 (phase 3 plus pipeline) themselves, as a merge commit, while its `test` check was red. Nothing blocked it because the ruleset was not applied yet.
- release.yml on `main` then ran: lint and build passed, test failed, so nothing was published and no tag was made. The pipeline worked as designed.
- The cause, found through public annotations (`ci.py`): the test job never built `luma_eq.dll`, which the equalizer tests load. Locally the DLL was present from an earlier build.
- PR #2 (`fix/ci-test-job`: annotations, checks on branch pushes, DLL built in the test job) was merged by the user. release.yml passed all jobs and published **v0.8.0**: `Luma-0.8.0-Windows-x64.zip` (56 MB, 635 files), `Luma-0.8.0-source.zip` (85 files, no binaries) and `SHA256SUMS.txt`.
- Step 9 check: both checksums match; the downloaded app's `--selftest` passed on an empty temporary profile.
- Found in step 9: SHA256SUMS.txt had Windows line endings, so `sha256sum -c` fails outside Windows. Fixed on branch `fix/sha256sums-lf` (waiting for a pull request; VERSION is unchanged, so merging it publishes nothing).
- Without `gh`, Claude reads check results from the public API (`/commits/<sha>/check-runs` and each run's `/annotations`), which needs no sign-in for a public repository.

Decided on 2026-12-23:
- D1: https://github.com/akshayshah18193/luma
- D2: public
- D3: MIT
- D4 to D7: the recommendations below
- Commits are authored as `akshayshah.1893@gmail.com`, at the user's choice; the unpublished history was rewritten from an older address before the first push.

## Goals

1. Luma's source lives in a GitHub repository, with the full local history.
2. `main` changes only through pull requests whose checks pass. Nobody pushes to it directly, including the owner and Claude.
3. Every merge to `main` that raises the version publishes a GitHub Release automatically. The release contains:
   - the **Windows application**: `Luma-<version>-Windows-x64.zip`, holding `Luma\Luma.exe`, its `_internal` folder and README.txt;
   - the **source code**: GitHub's automatic "Source code (zip)" and "(tar.gz)" for the tag, plus `Luma-<version>-source.zip` made with `git archive`;
   - `SHA256SUMS.txt` for both zips;
   - release notes taken from that version's section of CHANGELOG.md.
4. A release is built from a clean checkout by the pipeline, never from someone's machine. What is published is exactly what was tested.

## Where things stand

| Item | Now |
|---|---|
| Repository | https://github.com/akshayshah18193/luma (public). Local clone: `D:\project luma\Luma-Local-v0.2`. |
| Branches | `main` (v0.8.0), `fix/sha256sums-lf` (waiting for a PR), `phase-4-documents` (phase 4 work). |
| GitHub CLI | Installed at `C:\Program Files\GitHub CLI\gh.exe` but not signed in. |
| Builds | `Build.bat` on this PC. PyInstaller one-folder build (`release\Luma`, 134 MB, 594 files) plus a packaged selftest. |
| Version | Written by hand in README.txt ("Luma Desktop 0.8"), ui/Sidebar.qml ("v0.8") and CHANGELOG.md ("# 0.8 ..."). There is no single source. |
| Tests | `check.py`, `test_upgrade.py` (phases 0 to 3), `inspect_ui.py` (offscreen UI; it expects an audio output device), `bench_*.py`. |
| Binary in git | `luma_eq.dll`, built by hand from `equalizer.c` with MSVC. |

## Decisions needed from the user

| # | Decision | Recommendation | Why |
|---|---|---|---|
| D1 | Repository name and owner account | `luma-local` under your personal account | - |
| D2 | Public or private | **Public**, unless the code must stay private | With GitHub Free, branch protection and rulesets work on **public** repositories only; private repositories need GitHub Pro. Windows build minutes are also free for public repositories. Private repositories get 2,000 minutes a month on Free, and Windows minutes count double. Check current GitHub pricing before deciding. |
| D3 | License (needed if public) | MIT or Apache-2.0; or "All rights reserved" if you only want the code visible | A public repository without a license is visible but not reusable. |
| D4 | Should every merge release, or only merges that raise the version? | **Only when VERSION changes.** Other merges still build and test, but publish nothing | Merging a plan or doc fix should not create a release. A PR check reminds you when code changed but VERSION did not. |
| D5 | Form of the application download | **ZIP of the one-folder build** (Luma.exe plus `_internal`), as today | A one-file exe would unpack about 134 MB to a temporary folder on every start (slower), and antivirus tools flag self-unpacking exes more often. An installer stays in phase 8. |
| D6 | `luma_eq.dll` | **Build it in the pipeline from `equalizer.c`** and stop tracking the binary | Every published byte then comes from reviewed source. CompileEQ.bat keeps working locally. |
| D7 | Who merges pull requests | **You.** Claude opens pull requests and fixes review findings, but never merges and never pushes to `main` | Keeps a human decision on every release. |

## Branching strategy

- **`main`** is the only long-lived branch. It always builds, and its history is the release history. The existing `master` is renamed `main` before the first push.
- **Short-lived branches** start from `main` and end with a pull request into `main`:

  | Prefix | Use | Example |
  |---|---|---|
  | `phase-N-<topic>` | A roadmap phase | `phase-4-documents` |
  | `feat/<topic>` | A feature outside a phase | `feat/sleep-timer` |
  | `fix/<topic>` | A bug fix (patch release) | `fix/playlist-rename-focus` |
  | `docs/<topic>` | Plans and docs only (no release) | `docs/phase-5-plan` |
  | `ci/<topic>` | Pipeline and repository tooling | `ci/release-pipeline` |

- Pull requests are **squash-merged**: one commit on `main` per pull request, titled after it. Branches are deleted after merging.
- A long phase may merge in several pull requests (for example 4a extractors, 4b search). Each must leave `main` releasable. Only the last one raises VERSION.
- Hotfixes: branch `fix/...` from `main`, raise the patch number (0.9.0 to 0.9.1), and use a pull request as usual. There are no release branches. Luma ships one version at a time.

## Rules on `main` (GitHub ruleset)

A repository ruleset named `protect-main`, targeting the default branch, with **no bypass list** (the owner is included):

- Require a pull request before merging, with 0 approvals. GitHub does not let you approve your own pull request, so a required approval would block a single maintainer. Also require conversations to be resolved.
- Require these status checks, with the branch up to date before merging: `checks / lint`, `checks / test`, `checks / build`.
- Block force pushes and block deletion.
- Require linear history (matches squash merging).

Repository settings:
- Squash merge only; the default commit message is the pull request title and description.
- Delete head branches automatically.
- Allow GitHub Actions to create releases (`contents: write`) only in the release workflow; other workflows are read-only.
- Turn on secret scanning and Dependabot alerts. CodeQL is optional: it is free on public repositories.

## Versioning

- **One source of truth:** a `VERSION` file at the root holding plain semantic versioning, for example `0.8.0`.
  - `desktop.py` reads it and gives QML an `appVersion` value; the Sidebar shows it.
  - `desktop.spec` writes it into the exe's file properties (a Windows version resource).
  - `scripts/version_check.py` fails when README.txt's first line or the top heading of CHANGELOG.md does not match VERSION.
- CHANGELOG.md headings become `# 0.9.0 Documents you can find`. Older headings stay as they are.
- **When to bump:**
  - minor (0.8.0 to 0.9.0) for each roadmap phase;
  - patch (0.9.0 to 0.9.1) for fixes;
  - 1.0.0 at phase 8.
- Tags `v<version>` are created **only by the release workflow**, as annotated tags on the squash commit.

## The pipeline (GitHub Actions, `windows-2022` runners)

Two workflow files share one set of steps (a reusable workflow, `checks.yml`).

### `checks.yml`: runs on every pull request and every push to a branch

| Job | Steps |
|---|---|
| `lint` | Set up Python 3.12.4 and install requirements plus pyflakes. Run pyflakes on the app modules (the known legacy warning in app.py's HTTP handler is excluded by name). Run `scripts/version_check.py`. On pull requests, warn when code changed but VERSION did not (D4). |
| `test` | `check.py`; `test_upgrade.py` (every phase, each in its own temporary profile); `inspect_ui.py` in CI mode (see the next section). Test screenshots are uploaded as an artifact kept for 7 days. |
| `build` | Compile `luma_eq.dll` from `equalizer.c` with MSVC (D6). Run PyInstaller with `desktop.spec`. Run the packaged `Luma.exe --selftest` on a temporary profile. Run `scripts/package.py` to make the ZIP and checksums. Upload as a workflow artifact kept for 14 days, so every pull request has a test build to try. Fail if the ZIP grows more than 5 MB over the last release (PLAN.md budget) unless the pull request has the label `size-ok`. |

Pip downloads are cached by the hash of requirements.txt. Actions are pinned to full commit SHAs, and Dependabot proposes updates weekly, for both actions and pip.

### `release.yml`: runs on every push to `main` (that is, every merged pull request)

1. Read VERSION. If tag `v<version>` already exists, stop with "nothing to release" (D4). Re-running the workflow is safe.
2. Run `checks.yml` again on the merge commit, because `main` may differ from the tested branch.
3. Build as above, and make the source zip with `git archive --format zip --prefix Luma-<version>-source/ HEAD`.
4. Write SHA256SUMS.txt for both zips, and extract the `# <version>` section of CHANGELOG.md as the release notes.
5. Create the annotated tag `v<version>` and the GitHub Release (not a draft) with the two zips and SHA256SUMS.txt. GitHub adds its own source archives.
6. On any failure, nothing is tagged or published. Fix with a new pull request.

Only this workflow gets `permissions: contents: write`, and it uses the built-in `GITHUB_TOKEN`. No secrets are stored. Only one release job runs at a time (`concurrency: release`).

## Changes needed in the code before the pipeline can pass

| Change | Reason |
|---|---|
| Add `VERSION`, `scripts/version_check.py`, the `appVersion` value for QML, and the version resource in `desktop.spec` | Single version source |
| `scripts/package.py` makes the ZIP, the source zip and SHA256SUMS.txt; Build.bat calls it | The same packaging locally and in CI |
| `inspect_ui.py` CI mode: when Qt reports no audio output device, skip only the audio, EQ and meter checks and print "SKIPPED: no audio device". Everything else still runs | Hosted runners have no sound device. The README already notes that the UI test needs a 48 kHz output |
| ffmpeg is optional, as now. CI installs it, so the video seek and embedded-art checks run there too | More coverage on CI |
| `test_upgrade.py`: if the runner's disk cannot be watched, phases 2 and 3 report the live-watching checks as SKIPPED with the reason instead of failing | Runner disks are virtual. Expected to work (they report as fixed, not USB), but it must be verified rather than assumed |
| `Build.bat` returns the selftest's exit code and works from any current folder | Reliable in CI. The first local run this session failed only because of the working folder |
| A LICENSE file (D3), a pull request template with a checklist (tests run, VERSION and CHANGELOG, PLAN.md updated, no personal data in fixtures or screenshots), and `.gitattributes` | Repository basics |

## .gitignore (proposed, replaces the current one)

```gitignore
# Python
__pycache__/
*.py[cod]
.venv/
venv/
.pytest_cache/
.mypy_cache/

# PyInstaller and local build output
build/
dist/
release/
*.spec
!desktop.spec
*.log

# Release archives and old portable builds
*.zip
*.7z
Luma-Desktop-*/
SHA256SUMS.txt

# Compiled native code (built by CompileEQ.bat or CI; D6)
*.dll
*.obj
*.exp
*.lib
*.pdb

# Luma runtime data, if a profile is ever placed inside the project
*.db
*.db-journal
*.db-wal
*.db-shm
*.damaged-*
*.bak-*
library.json
ui.ini
desktop.lock
thumbs/
covers/

# Screenshots and test output (may show personal libraries). Images meant for docs go in docs/images/.
*.png
*.jpg
*.jpeg
!docs/images/**
inspect-output/

# Editors and OS
.vscode/
.idea/
*.swp
Thumbs.db
desktop.ini
.DS_Store

# Local tool settings
.claude/settings.local.json
archive/
```

`.gitattributes`:
```gitattributes
* text=auto
*.bat text eol=crlf
*.py text eol=lf
*.qml text eol=lf
*.md text eol=lf
*.ico binary
*.png binary
```

## Rollout, in order

Notes from carrying it out:
- The repository was created on github.com by the user, and `main` was pushed by the user.
- The GitHub CLI was not found on this PC afterwards. Steps 3, 4 (opening the pull request) and 6 can be done on github.com instead; the exact settings are listed below.
- Phase 3 needed no rebase: `phase-3-durable` already sits on top of `main`.

| Step | Who | What |
|---|---|---|
| 1 (done) | You | Decide D1 to D7. Install the GitHub CLI (`winget install GitHub.cli`) and run `gh auth login` yourself; Claude never handles your password or token. Or create the empty repository on github.com without a README, license or .gitignore. |
| 2 (done) | Claude | Create the repository with `gh repo create` (if you chose the CLI), rename `master` to `main`, add the remote and push `main` (the 0.7 baseline). It has no workflows, so nothing runs. |
| 3 | Claude, with your OK | Apply the `protect-main` ruleset with `gh api`, at first without required checks, because GitHub only offers checks it has already seen run. Set the repository options listed above. |
| 4 (in progress) | Claude | Rebase the phase 3 work onto `main` as branch `phase-3-durable`. Add a `ci/release-pipeline` branch on top with the files from this plan (.gitignore, .gitattributes, VERSION 0.8.0, LICENSE, workflows, scripts, CI mode in tests). Push and open **one** pull request: "0.8.0: Nothing gets lost, plus release pipeline". |
| 5 | Pipeline | Runs lint, test and build on the pull request. Claude fixes failures by pushing to the branch. You download the build artifact and try it. |
| 6 | Claude, with your OK | Add the three checks as required in the ruleset, now that GitHub knows them. |
| 7 | You | Squash-merge the pull request. |
| 8 | Pipeline | release.yml publishes **v0.8.0** with the app ZIP, the source zip and checksums. |
| 9 | You and Claude | Download v0.8.0, check SHA256SUMS, and run it on a clean profile (Windows Sandbox if available). Record the result here and set this plan to "Done". |
| 10 | - | Phase 4 starts on `phase-4-documents` from `main`. |

## The everyday cycle (after rollout)

```
main ──► branch (phase-/feat-/fix-/docs-) ──► commits ──► push ──► pull request
   ▲                                                                  │ checks: lint, test, build (+ test build artifact)
   │                                                                  ▼
   └──── release.yml: tag v<version>, GitHub Release ◄──── you squash-merge (VERSION raised → release; otherwise none)
```

- Claude works on branches, pushes, opens pull requests and keeps PLAN.md current. You review, try the PR build and merge.
- Fixing a bad release: releases are never edited in place. Fix forward with a patch release. If a release is harmful, mark it as a pre-release or delete its assets, and note it in CHANGELOG.md.
- Undoing a merge: revert the squash commit through a pull request, then release a patch.

## Risks

| Risk | Mitigation |
|---|---|
| Private repository on GitHub Free cannot enforce PR-only `main` | D2: make it public, or use GitHub Pro |
| Hosted runners behave differently (no audio, virtual disks, software rendering) | CI mode skips only checks that need hardware, and says so. Runner results are compared with local runs during rollout step 5 |
| Unsigned exe triggers SmartScreen warnings for people who download it | Documented in the release notes. Code signing stays in phase 8 |
| PyInstaller or PySide6 updates change the build | Versions pinned in requirements.txt. Dependabot pull requests must pass the same checks, including the size check |
| Personal data reaching the repository or a release | Fixtures are synthetic; the .gitignore excludes screenshots and runtime data; the pull request checklist covers it; the release contains only the build and `git archive` output |
| Windows build minutes (private repository) | About 10 to 15 minutes per run (estimate, measured during rollout), counted double on private repositories |

## Done when

Rollout step 9 succeeds: v0.8.0 is published by the pipeline from a squash-merged pull request, its checksums match, it runs from the ZIP, and a direct push to `main` is refused (tested once with a dry run).
