# Hermes Tag after install

[English](after-install.md) · [中文](after-install.zh-CN.md)

Hermes installs this plugin by cloning the repo; it does not install Python dependencies from `pyproject.toml`.

## Install paths — who does what

**Already running Hermes with Feishu?** Then a human has to do exactly one thing; an AI agent can do the rest.

- **Human (once, approval-gated):** in the Feishu app's **权限管理 (Permissions)**, add the sensitive scope `im:message.group_msg` and get it approved by an org admin. This is the one step the installing developer usually cannot self-serve. Without it, @-driven Tier-1 memory still works, but unmentioned background context silently degrades.
- **Agent:** install the plugin, write the config block, restart the gateway, and verify. See [AGENTS.md](AGENTS.md).

**Don't have Hermes + Feishu yet?** Do the full Feishu console setup below first, then follow the path above.

### Feishu console setup (from scratch — human, one-time)

Do these on [open.feishu.cn](https://open.feishu.cn) (开发者后台). Console labels can shift between Feishu versions; if a label differs, match by intent.

1. **创建企业自建应用 (create a custom app)** → record **App ID** and **App Secret** → set them as `FEISHU_APP_ID` / `FEISHU_APP_SECRET` in the Hermes environment.
2. **添加应用能力 → 机器人 (enable the Bot capability).**
3. **权限管理 (Permissions)** → add scopes: `im:message` (read messages + download media) and `im:message.group_msg` (**sensitive — requires org admin / security approval**; the one step a developer may not be able to self-serve).
4. **事件订阅 (Event subscription)** → use **长连接 / long-connection (websocket)** delivery and subscribe to the message-receive event (`im.message.receive_v1`).
5. **版本管理与发布 (Versions & release)** → create a version, set **可用范围 (availability)**, and release (org-admin approval may be required).
6. **Add the bot to each pilot group** → record the group **chat_id** (`oc_...`), the **bot_open_id** (`ou_...`), and your **admin open_id** (`ou_...`).

## Required env

Set these in the same environment as Hermes:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `SLACK_BOT_TOKEN` (only when enabling Slack)
- `SLACK_APP_TOKEN` (only when enabling Slack Socket Mode)

Use **Python 3.14**. Hermes v0.22.5 pins `lark-oapi` to 1.6.8 and v0.23.5 pins it to 1.7.5.
From 0.23.6, the `feishu` plugin supplies `lark-oapi` (`>=1.7.5,<2`).

Feishu and DingTalk are built in through Hermes 0.23.5. From 0.23.6, Hermes installs Nous
Research's official `feishu` plugin at gateway startup if the profile has Feishu credentials.
If `security.allow_lazy_installs` is off, run `hermes plugins install feishu` instead.
For DingTalk, run `hermes plugins install dingtalk` to install the Hermes Labs plugin
(not supported by Nous Research). Restart the gateway after installing or updating either plugin.
Tag skips only the missing platform; Slack-only use needs neither plugin.

## Minimal config

> Agents: prefer the annotated template in [AGENTS.md](AGENTS.md) §3 — it marks each field `AGENT-SET` vs `HUMAN-PROVIDED`. The block below is the same values without provenance markers.

```yaml
plugins:
  enabled:
    - hermes-tag

platforms:
  feishu:
    require_mention: false  # required so Feishu delivers unmentioned group messages to the adapter
    extra:
      feishu_tag:
        enabled: true
        enabled_chats:
          - oc_xxx_pilot_chat
          - oc_xxx_second_pilot_chat
        bot_open_id: ou_xxx_bot_open_id
        granted_scopes:
          - im:message.group_msg
        admins:
          - ou_xxx_admin_open_id
        encryption_posture: plaintext-db-on-local-disk
        max_context_chars: 4000
```

The plugin also accepts the legacy top-level `extra.feishu_tag` shape and bridges it into the Feishu platform config at load time. When Tag is not enabled for a platform, the adapter factory falls back to the native adapter. If `<platform>_tag.enabled: true` and Tag cannot start, that platform stays down and Hermes logs `Failed to create adapter for platform`. Fix the config, or set Tag's `enabled: false` and `require_mention: true` for the platform.

## Slack config

After installing/enabling `hermes-tag`, generate the Slack App Manifest from the same Hermes install so plugin slash commands such as `/tag` are included. Run the commands below from the installed plugin's repo directory (where Hermes cloned `hermes-tag`); the `docs/slack-manifest-add-tag.py` path is relative to it:

```bash
hermes slack manifest --write /tmp/hermes-slack-manifest.json --name "Hermes Tag"
python docs/slack-manifest-add-tag.py /tmp/hermes-slack-manifest.json
grep '"/tag"' /tmp/hermes-slack-manifest.json
```

In Slack, open **api.slack.com/apps → your app → Features → App Manifest → Edit**, paste the generated manifest, save, and reinstall the app if Slack prompts. Socket Mode still delivers command events over the app token; the manifest `url` field is only required by Slack's schema. Restart the gateway after saving so the Slack Socket Mode handler rebuilds its native command matcher with plugin commands such as `/tag`.

Then add Slack as a sibling of `feishu` in the target profile:

```yaml
platforms:
  slack:
    enabled: true
    require_mention: false   # required so ambient messages reach Tier-0 context
    reply_in_thread: false   # group replies stay in the main channel
    extra:
      slack_tag:
        enabled: true
        enabled_chats:
          - C_TEST_CHANNEL_ID
        admins:
          - U_YOUR_USER_ID
        encryption_posture: plaintext-db-on-local-disk
        # db_path / media_cache_dir are optional — omit to use the per-profile plugin-data/hermes-tag defaults.
        # Set ABSOLUTE paths only to override, e.g.:
        #   db_path: /ABSOLUTE/HERMES_HOME/plugin-data/hermes-tag/slack-tag.sqlite3
        #   media_cache_dir: /ABSOLUTE/PATH/slack-tag-media
```

Native `/tag ...` works only after the Slack App manifest contains `/tag` and the gateway has restarted with the `hermes-tag` plugin loaded. Before the manifest save, Slackbot rejects `/tag` before Hermes sees it; before the gateway restart, Slack may accept `/tag` but report that the app did not respond. Use a leading space (` /tag admin count`) only as a temporary smoke fallback.

## Scope/privacy status

- `im:message.group_msg` is required for receive-all Tier-0/L2 behavior.
- If that scope is missing, unmentioned background context degrades; @-driven Tier-1 memory still works.
- Tell pilot groups: all messages in `enabled_chats` may be stored locally for short-term context; only @ interactions create long-term memory.
- Add every approved pilot chat to `enabled_chats`; keep non-approved groups out of this list so their traffic passes through without plugin storage.

## Feishu onboarding and live verification

Run this sequence for each profile that enables the plugin. Replace
`PROFILE`, `CHAT_ID`, `BOT_OPEN_ID`, and `ADMIN_OPEN_ID` with the target
profile and Feishu IDs.

1. Install and enable the plugin.

   ```bash
   hermes --profile PROFILE plugins list --plain --no-bundled
   ```

   The plugin should appear as enabled. If it is installed globally but not
   visible to the profile, link or install it into that profile's plugin path
   before restarting the gateway.

2. Confirm the config boundary.

   ```yaml
   platforms:
     feishu:
       require_mention: false
       extra:
         feishu_tag:
           enabled: true
           enabled_chats:
             - CHAT_ID
             # Add one line per approved pilot group.
           bot_open_id: BOT_OPEN_ID
           granted_scopes:
             - im:message.group_msg
           admins:
             - ADMIN_OPEN_ID
   ```

   `enabled_chats` is the storage and processing boundary. Messages from other
   chats pass through the built-in Feishu adapter and must not be stored by this
   plugin.

3. Restart the gateway and check that Feishu is connected.

   ```bash
   hermes --profile PROFILE gateway restart
   hermes --profile PROFILE gateway list
   tail -n 80 ~/.hermes/profiles/PROFILE/logs/gateway.log
   ```

   A healthy start includes `Connected in websocket mode (feishu)` and
   `Gateway running with N platform(s)` (N = 1 with Feishu only, 2 with Feishu + Slack).

4. Verify mention gating.

   In the pilot group, send:

   ```text
   /tag admin count
   ```

   Expected: no reply.

   Then send:

   ```text
   /tag admin count @BOT_NAME
   ```

   Expected: `tier0=... tier1=... standing_jobs=...`.

   This guards against plugin commands accidentally bypassing the normal group
   mention requirement.

5. Verify Tier-0/L2 background context.

   Send an unmentioned background message in the pilot group:

   ```text
   Background: the test project deadline is Friday.
   ```

   Then ask with a mention:

   ```text
   When is the test project due? @BOT_NAME
   ```

   Expected: the answer uses Friday. If it does not, check that
   `im:message.group_msg` is granted and present in `granted_scopes`.

6. Verify reply-media handling.

   Send an image in the pilot group. Reply to that image with a mentioned
   question:

   ```text
   What is in this image? @BOT_NAME
   ```

   Expected: the gateway routes native vision with the replied image attached.
   If the image is unavailable, check Feishu message history/media scopes and
   the plugin media cache path.

7. Verify control commands.

   Plugin commands are namespaced under `/tag` so they do not collide with
   Hermes core commands.

   ```text
   /tag help @BOT_NAME
   /tag status @BOT_NAME
   /tag admin count @BOT_NAME
   /tag admin clear @BOT_NAME
   /tag standing add weekly-Friday-10:00 Asia/Shanghai summary @BOT_NAME
   /tag standing confirm @BOT_NAME
   /tag standing list @BOT_NAME
   /tag standing cancel JOB_ID @BOT_NAME
   ```

   Legacy `/admin` and `/standing` aliases may still work for compatibility,
   but new runbooks and tests should use `/tag ...`.

8. Verify admin clear semantics.

   `/tag admin clear @BOT_NAME` must clear plugin storage only. The expected reply is:

   ```text
   cleared; send /new to reset the conversation
   ```

   Send the native `/new` command to reset the Hermes conversation. Only then
   ask about information that was only present before the clear. The bot should
   not answer from the old Hermes session. The plugin audit log records
   `admin_clear`, not a Hermes session reset.

## Slack onboarding and live verification

Run this sequence for each profile that enables Slack. Replace `PROFILE`, `CHANNEL_ID`, and `ADMIN_USER_ID`.

1. Confirm plugin enabled and `/tag` present in the generated Slack manifest.

   ```bash
   hermes --profile PROFILE plugins list --plain --no-bundled
   hermes slack manifest --write /tmp/hermes-slack-manifest.json --name "Hermes Tag"
   python docs/slack-manifest-add-tag.py /tmp/hermes-slack-manifest.json
   grep '"/tag"' /tmp/hermes-slack-manifest.json
   ```

2. Save `/tmp/hermes-slack-manifest.json` in Slack App Manifest and reinstall if prompted.

3. Confirm profile config includes Slack.

   ```yaml
   platforms:
     slack:
       enabled: true
       require_mention: false
       reply_in_thread: false
       extra:
         slack_tag:
           enabled: true
           enabled_chats:
             - CHANNEL_ID
           admins:
             - ADMIN_USER_ID
   ```

4. Restart and verify both platforms connect.

   ```bash
   hermes --profile PROFILE gateway restart
   grep -iE "slack connected|feishu connected|Gateway running" \
     ~/.hermes/profiles/PROFILE/logs/gateway.log | tail
   ```

5. In the Slack test channel, verify context and commands.

   ```text
   Background: the Slack test deadline is Friday.
   @Hermes Tag when is the Slack test deadline?
   /tag admin count
   ```

   Expected: the answer uses Friday, replies appear in the main channel, and `/tag admin count` returns `tier0=... tier1=... standing_jobs=...`.

## Troubleshooting checklist

- Feishu does not start: through Hermes 0.23.5 the base adapter is
  `plugins.platforms.feishu.adapter`; from 0.23.6 verify the `feishu` platform
  plugin is enabled. If the log says `Failed to create adapter for platform`,
  check the Tag configuration and the adapter error.
- DM works but group does not respond: verify group messages include a real
  Feishu mention payload under `event.message.mentions` and that
  `bot_open_id` matches the bot.
- Background context is ignored: verify `im:message.group_msg` in the Feishu
  app permissions and in `granted_scopes`.
- Commands reply without a mention: group command gating is broken. In groups,
  `/tag ...` must require `@BOT_NAME`; only DMs may run commands without a
  mention.
- Old facts remain after `/tag admin clear`: clear removes plugin data only.
  Send the native `/new` command to reset the Hermes conversation.

- Slackbot says `/tag` is not a valid command: regenerate `hermes slack manifest` after `hermes-tag` is enabled, save it in Slack App Manifest, and reinstall the app if prompted.
- Slackbot says `/tag` failed because the app did not respond: the manifest is saved, but the running Socket Mode matcher is stale. Restart the gateway and verify `/tag` appears after running `docs/slack-manifest-add-tag.py` on the generated manifest.

## Upgrading to v0.5.1

Update Hermes Tag to 0.5.1 **before** upgrading Hermes past 0.23.5. Tag 0.5.0
does not load on 0.23.6 or later; Hermes then serves Feishu through its native
adapter, where `require_mention: false` can admit unmentioned group messages.
Do not roll back only Tag to 0.5.0 on those versions: roll back Hermes too, or
set `require_mention: true` first. On any Hermes version, set it to `true` before
disabling or removing Tag. No storage migration is needed from 0.5.0.

How to update depends on how Tag was installed:

- From git (`hermes plugins install DanielLi202/hermes-tag`): `hermes plugins update hermes-tag`.
- Pinned with `--ref`: reinstall with `--force --ref <full commit SHA of v0.5.1>`; `update` keeps the pin.
- From the Hermes catalog (`hermes plugins install hermes-tag`): `hermes plugins update hermes-tag` installs the
  version the catalog pins. Until the catalog lists 0.5.1, stay on Hermes 0.23.5 or earlier, or reinstall from git.

Then restart the gateway and check that `hermes plugins list --plain --no-bundled` shows 0.5.1.

## Upgrading from v0.4.0: move retained data once

Hermes Tag v0.5.0 requires Hermes >=0.22.5 with Python 3.14. With no explicit `db_path`,
all platforms now store their SQLite file under `<hermes home>/plugin-data/hermes-tag/`;
the matching `.media` directory follows that path. Explicit `db_path` values are unchanged.
There is **no automatic migration**. Without this move, the new default opens an empty DB.

Stop the target profile's gateway before moving anything. Record its old working directory
(the v0.4.0 relative default was opened there), then substitute the actual directories below:

```bash
hermes --profile PROFILE gateway stop
OLD_CWD=/absolute/old/gateway/working-directory
PROFILE_HOME=/absolute/hermes/home/for/PROFILE
mkdir -p "$PROFILE_HOME/plugin-data/hermes-tag"
# Repeat for slack or dingtalk if used. Both sources below are the OLD paths.
# Check that neither destination already exists before moving; do not overwrite retained data.
test ! -e "$PROFILE_HOME/plugin-data/hermes-tag/feishu-tag.sqlite3" &&
test ! -e "$PROFILE_HOME/plugin-data/hermes-tag/feishu-tag.sqlite3.media" &&
mv -n "$OLD_CWD/feishu-tag.sqlite3" "$PROFILE_HOME/plugin-data/hermes-tag/" &&
mv -n "$OLD_CWD/feishu-tag.sqlite3.media" "$PROFILE_HOME/plugin-data/hermes-tag/"
```

Only after both moves succeed and their contents have been verified, run
`hermes --profile PROFILE gateway start`.

Keep the gateway stopped if either move fails. If rolling back to v0.4.0, stop the gateway,
move **both** the DB and its `.media` directory back to the recorded old working directory,
then roll back the plugin and Hermes before starting it again. A code-only rollback opens
an empty DB at the old default. Do not move data when keeping an explicit `db_path`.
