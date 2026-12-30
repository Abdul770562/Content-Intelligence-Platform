# Development setup record

How this repository and its Claude Code tools were set up. Project status is in [progress.md](../progress.md).

**Last verified:** 2026-12-13

## Repository

| Item | Value |
|---|---|
| Project | Groundwork, named Contigence since 2026-12-30 |
| GitHub | https://github.com/Abdul770562/Content-Intelligence-Platform (public) |
| Remote | `origin`, the GitHub URL above, for fetch and push |
| Branch | `main`, set to track `origin/main` |
| History | New: GitHub had no commits or files when this was cloned |

## Claude Code

| Item | Value |
|---|---|
| Claude Code | 2.1.346 (VS Code extension, Windows 11) |
| Plugin | Matt Pocock Skills v1.3.1, `mattpocock-skills@claude-plugins-official` |
| Source | https://github.com/mattpocock/skills, through Anthropic's marketplace `anthropics/claude-plugins-official` |
| Audited commit | `49dd158d1076134a641b33efb035946536778336` |
| Scope | Local: active only in this repository, on this computer |
| Settings file | `.claude/settings.local.json`, ignored by Git |

No other third-party plugins are installed for this repository. On 2026-12-30, with the owner's approval, the [unslop](https://heydamir.design/unslop) design skill by Damir Sokolovsky (CC BY 4.0) was installed at user level and used for the Contigence interface ([D-045](DECISIONS.md#d-045-contigence-interface-sidebar-shell-and-galley-review)); its credit is in the README.

## Verification (2026-12-13)

| Check | Result |
|---|---|
| Marketplace still offers the audited commit | Pass |
| Installed files match the audited source | Pass, apart from npm release tools that Claude Code added and the skills don't use |
| 27 skills available; no hooks, agents or MCP servers | Pass |
| `/mattpocock-skills:grill-me` works when typed | Pass |
| `/mattpocock-skills:diagnosing-bugs` works when typed | Pass |
| Claude chooses `tdd` by itself for a test-first request | Pass |
| Claude chooses `diagnosing-bugs` by itself for a flaky-test question | **No**: it answered without the skill |
| Plugin inactive in an unrelated folder | Pass |
| User-level Claude settings unchanged | Pass |
| No secrets or environment files in the repository | Pass |

Each behaviour check was run once, using Sonnet with only the Skill tool enabled.

## Using the skills

- Automatic use isn't guaranteed. Type the command when a skill matters, for example `/mattpocock-skills:diagnosing-bugs`.
- `implement` commits its work. Use it only when a commit is wanted.
- `setup-matt-pocock-skills` edits `CLAUDE.md` and adds files under `docs/`. It has not been run; don't run it without the owner's approval.
- `domain-modeling` writes its own glossary and decision files. This project records decisions in [DECISIONS.md](DECISIONS.md).
- `code-review` and `research` start subagents, which use more tokens.
- The plugin can update itself. To check, compare the commit above with this repository's entry in `%USERPROFILE%\.claude\plugins\installed_plugins.json`.

## Rollback

From the repository root in PowerShell. The version number in the path changes when the extension updates.

```powershell
$claude = "$env:USERPROFILE\.vscode\extensions\anthropic.claude-code-2.1.346-win32-x64\resources\native-binary\claude.exe"

# Turn off; use "enable" to turn it back on
& $claude plugin disable mattpocock-skills@claude-plugins-official --scope local

# Remove from this repository
& $claude plugin uninstall mattpocock-skills@claude-plugins-official --scope local
```

**Don't run `plugin marketplace remove` while another folder uses this plugin.** In a test with two repositories, removing the marketplace from one, even with `--scope local`, uninstalled the plugin from both. Disabling or uninstalling affected only one.

Uninstalling leaves the marketplace entry in `.claude/settings.local.json` and the cached plugin files. Both are harmless.

A copy of the user-level settings and plugin records from before this setup is in `%USERPROFILE%\.claude\backups\2026-12-13-pre-groundwork\`.
