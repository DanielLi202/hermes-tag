# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.5.1] - Unreleased

### Fixed

- Keep loading when Hermes no longer bundles DingTalk or Feishu in core: wrap the adapter registered by the
  `dingtalk` / `feishu` platform plugin instead (read via `gateway.platform_registry`), and skip only that
  platform's wrapper when no adapter is registered, instead of failing the whole plugin.
- Use Hermes's plugin loader namespace so updating or disabling Feishu takes effect on reload,
  and profiles in the same process do not share the wrapped adapter.

### Changed

- Remove the pip entry point. Install with `hermes plugins install DanielLi202/hermes-tag`.
- On all supported Hermes versions, an enabled Tag adapter that cannot start leaves that platform
  down and logs an ERROR instead of silently starting the native adapter.
- Plugin logger names now use `hermes_plugins.hermes_tag.src.hermes_tag.*`.
- CI tests Hermes v0.22.5, v0.23.5, and main with the split platform plugins. The main leg uses
  pinned revisions for pushes and pull requests and follows upstream heads weekly.

## [0.5.0] - 2026-11-03

### Changed

- Require Hermes >=0.22.5 (tested at v0.22.5), Python 3.14, and the upstream lark-oapi 1.6.8 pin.
- Preserve bundled platform registration, six-part Feishu extraction, event fields, and Slack native thread context.
  The native thread context gets at most half of the remaining context budget; when longer, its oldest messages are
  dropped first (the thread-context header and end marker are kept), so Tag evidence is never crowded out.
- Default SQLite storage is now `<hermes home>/plugin-data/hermes-tag/<platform>-tag.sqlite3`,
  with its matching `.media` directory. No automatic migration: stop the gateway and move both
  from the old gateway working directory as described in after-install.md. Explicit `db_path` is unchanged.
- Remove the Slack native slash-command patch; use `@bot /tag ...` if Slack's 50-command limit truncates `/tag`.
- Contract stubs are opt-in; CI also checks real Hermes v0.22.5 validation, install, and runtime compatibility.
- `/tag admin clear` no longer resets the Hermes session, which it did through private gateway runner state
  (catalog rule 9). It clears plugin data only and replies `cleared; send /new to reset the conversation`. The
  `session_reset_degraded` metric is gone.
- README security section now states what Tier-0 and Tier-1 store (message text, question and reply) and their
  retention, the Feishu Open API calls the plugin makes, and the cron jobs standing work creates.

### Fixed

- Audit events no longer store a 240-character context preview, which contained message text. Rows already
  written are scrubbed when the store opens.
- `/tag admin clear` now cancels the Hermes cron jobs behind the chat's standing jobs, as `disable` does. Before,
  they kept posting after clear and could no longer be listed or cancelled.
- A message that has its own attachments and also quotes media keeps both sets of paths on its Tier-0 row, so
  clear and eviction delete all of them. Before, the quoted media's paths replaced the message's own paths, and its
  own attachment copies were left on disk.

## [0.4.0] - 2026-07-09

### Added

- Verify the Feishu `im:message.group_msg` grant once per process and alert admins when config and app permissions disagree.
- `docs/known-limits.md` mapping common "bot looks broken" symptoms to Feishu-platform / hermes-core limits, linked from both READMEs.
- `/tag status` now renders the capability-check verdict (`capability_check=ok|mismatch|upgrade_available|unknown`).

### Fixed

- Normalize Feishu inbound sender identity to scope-independent open_id (`ou_...`), keeping admin checks and stored authors stable even when employee-id scope is granted.

## [0.3.0] - 2026-06-29

### Added

- DingTalk (钉钉) channel support via `DingTalkTagAdapter` (`platforms/dingtalk.py`), wrapping Hermes's
  built-in DingTalk Stream-Mode adapter with the same mixin pattern as Slack; `dingtalk_tag` config block,
  registration with fail-safe fallback to the base adapter, and `tests/test_dingtalk_seam.py`.
- `docs/dingtalk.md` documenting setup and the DingTalk capability limit.

### Notes

- DingTalk has no equivalent of Feishu's `im:message.group_msg`: bots only receive @-mention messages in
  groups, so ambient group context (Tier-0) is unavailable on DingTalk and the plugin degrades to @-only
  Tier-1 memory there. See `docs/dingtalk.md` and `docs/design/0.3.0-dingtalk-plan.md`.

## [0.2.0] - 2026-06-26

### Added

- Per-chat Tier-0 short-term context for enabled chats.
- @-derived Tier-1 long-term memory with consolidation and tombstone handling.
- Explicit `ContextSelector` scopes for `focused_reply`, `deictic_recent`, and plain messages.
- Cron-backed standing jobs with confirmation, listing, cancellation, pause, and enable flows.
- Privacy lifecycle controls around the allowlist boundary, admin clear/disable, and audit logging.
- `/tag` namespaced commands for admin, standing-job, help, and status flows.

### Changed

- Renamed the plugin to `hermes-tag` (package `hermes_tag`, manifest name `hermes-tag`, label "Hermes Tag"); the overridden platform remains `feishu`.
- Refactored the plugin around a platform-agnostic `TagAdapterMixin`, narrowing the per-platform seam.
- Removed obsolete root `channels/` and `core/` import shims after verifying the pinned Hermes loader imports only root `__init__.py` and `plugin.yaml`.
- Kept `manifest_version: 1`; the pinned Hermes installer accepts version 1 and rejects only versions above its supported maximum.
- Cleaned repository hygiene by removing the stray `:memory:` artifact and relocating internal design documents to `docs/design/`.
