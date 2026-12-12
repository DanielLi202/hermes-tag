# Hermes Tag 安装后说明

[English](after-install.md) · [中文](after-install.zh-CN.md)

Hermes 通过克隆仓库的方式安装本插件；它不会从 `pyproject.toml` 安装 Python 依赖。

## 安装路径：谁做什么

**已经在用 Hermes 和飞书了？** 那只需要人工做一件事，其余都可以由 AI agent 完成。

- **人工（仅一次，需要审批）：** 在飞书应用的**权限管理**中添加敏感权限 `im:message.group_msg`，并取得组织管理员的批准。这一步通常是负责安装的开发者无法自行完成的那一步。没有它，@ 驱动的 Tier-1 记忆仍然可用，但未被 @ 的背景上下文会静默退化。
- **Agent：** 安装插件、写入配置块、重启网关并验证。见 [AGENTS.md](AGENTS.md)。

**还没有 Hermes + 飞书？** 先按下面完成完整的飞书控制台设置，再走上面的路径。

### 飞书控制台设置（从零开始：人工操作，仅一次）

在 [open.feishu.cn](https://open.feishu.cn)（开发者后台）完成以下操作。控制台标签在不同飞书版本之间可能变化；如果标签不一致，请按意图对应。

1. **创建企业自建应用**，记录 **App ID** 和 **App Secret**，并在 Hermes 环境中设置为 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`。
2. **添加应用能力 → 机器人**（启用机器人能力）。
3. **权限管理**：添加权限 `im:message`（读取消息 + 下载媒体）和 `im:message.group_msg`（**敏感权限，需要组织管理员 / 安全审批**；这是开发者可能无法自行完成的一步）。
4. **事件订阅**：使用**长连接**投递，并订阅消息接收事件（`im.message.receive_v1`）。
5. **版本管理与发布**：创建一个版本，设置**可用范围**，然后发布（可能需要组织管理员批准）。
6. **把机器人加到每个试点群**，记录群的 **chat_id**（`oc_...`）、**bot_open_id**（`ou_...`）以及你自己的**管理员 open_id**（`ou_...`）。

## 必需环境变量

在与 Hermes 相同的环境中设置：

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `SLACK_BOT_TOKEN`（仅在启用 Slack 时）
- `SLACK_APP_TOKEN`（仅在启用 Slack Socket Mode 时）

使用 **Python 3.14**。Hermes v0.22.5 把 `lark-oapi` 固定为 1.6.8，v0.23.5 固定为 1.7.5。
从 0.23.6 起，`feishu` 插件提供 `lark-oapi`（`>=1.7.5,<2`）。

Hermes 0.23.5 及以前内置飞书和钉钉适配器。从 0.23.6 起，如果当前配置有飞书凭据，
Hermes 会在网关启动时安装 Nous Research 官方的 `feishu` 插件。
如果关闭了 `security.allow_lazy_installs`，请改为运行 `hermes plugins install feishu`。
钉钉请运行 `hermes plugins install dingtalk` 来安装 Hermes Labs 插件
（Nous Research 不支持该插件）。安装或更新任一插件后请重启网关。
Tag 只跳过缺失的平台；只用 Slack 时两者都不需要安装。

## 最小配置

> Agent 注意：优先使用 [AGENTS.md](AGENTS.md) 第 3 节的带注释模板，它会把每个字段标记为 `AGENT-SET` 或 `HUMAN-PROVIDED`。下面的配置块是相同的值，但去掉了来源标记。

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

插件也接受旧的顶层 `extra.feishu_tag` 结构，并在加载时把它桥接到飞书平台配置中。当 Tag 未针对某个平台启用时，适配器工厂会回退到原生适配器。如果 `<platform>_tag.enabled: true` 且 Tag 无法启动，对应平台将保持停机，Hermes 会记录 `Failed to create adapter for platform`。请修复配置，或为该平台设置 Tag 的 `enabled: false` 并把 `require_mention` 设为 `true`。

## Slack 配置

安装并启用 `hermes-tag` 后，从同一个 Hermes 安装中生成 Slack App Manifest，确保包含 `/tag` 等插件斜杠命令。在已安装插件的仓库目录下运行下面的命令（Hermes 把 `hermes-tag` 克隆到的目录）；`docs/slack-manifest-add-tag.py` 的路径是相对于该目录的：

```bash
hermes slack manifest --write /tmp/hermes-slack-manifest.json --name "Hermes Tag"
python docs/slack-manifest-add-tag.py /tmp/hermes-slack-manifest.json
grep '"/tag"' /tmp/hermes-slack-manifest.json
```

在 Slack 中，打开 **api.slack.com/apps → your app → Features → App Manifest → Edit**，粘贴生成的 manifest，保存；如果 Slack 提示，再重新安装应用。Socket Mode 仍通过应用令牌投递命令事件；manifest 中的 `url` 字段只是 Slack 的 schema 要求。保存后请重启网关，让 Slack Socket Mode 处理程序用插件命令（例如 `/tag`）重建原生命令匹配器。

然后在目标配置中把 Slack 加为 `feishu` 的同级项：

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

只有当 Slack App manifest 包含 `/tag` 且网关已在加载 `hermes-tag` 插件的情况下重启后，原生 `/tag ...` 命令才能工作。在 manifest 保存之前，Slackbot 会在 Hermes 看到命令之前就拒绝 `/tag`；在网关重启之前，Slack 可能会接受 `/tag`，但会报告应用没有响应。用前导空格（` /tag admin count`）只作为临时的冒烟验证办法。

## 权限与隐私状态

- Tier-0/L2 的接收全部消息行为需要 `im:message.group_msg`。
- 如果缺少该权限，未被 @ 的背景上下文会退化；@ 驱动的 Tier-1 记忆仍然可用。
- 请告知试点群：`enabled_chats` 中的全部消息可能会在本地存储为短期上下文；只有 @ 互动会创建长期记忆。
- 把每个获批的试点群都加入 `enabled_chats`；未获批的群不要加入该列表，这样它们的流量将不经插件存储直接通过。

## 飞书接入与线上验证

对每个启用插件的配置运行以下步骤。把 `PROFILE`、`CHAT_ID`、`BOT_OPEN_ID` 和 `ADMIN_OPEN_ID` 替换为目标配置和飞书 ID。

1. 安装并启用插件。

   ```bash
   hermes --profile PROFILE plugins list --plain --no-bundled
   ```

   插件应显示为已启用。如果插件是全局安装的、但当前配置看不到它，请在重启网关前把它链接或安装到该配置的插件路径。

2. 确认配置边界。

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

   `enabled_chats` 是存储与处理的边界。其他群的消息会经过内置的飞书适配器，本插件不得存储它们。

3. 重启网关并确认飞书已连接。

   ```bash
   hermes --profile PROFILE gateway restart
   hermes --profile PROFILE gateway list
   tail -n 80 ~/.hermes/profiles/PROFILE/logs/gateway.log
   ```

   健康启动时应包含 `Connected in websocket mode (feishu)` 和
   `Gateway running with N platform(s)`（只用飞书时 N = 1，飞书 + Slack 时 N = 2）。

4. 验证 @ 门控。

   在试点群中发送：

   ```text
   /tag admin count
   ```

   期望：没有回复。

   然后发送：

   ```text
   /tag admin count @BOT_NAME
   ```

   期望：`tier0=... tier1=... standing_jobs=...`。

   这一步可以防止插件命令意外绕过群内的常规 @ 要求。

5. 验证 Tier-0/L2 背景上下文。

   在试点群中发送一条未被 @ 的背景消息：

   ```text
   Background: the test project deadline is Friday.
   ```

   然后带 @ 提问：

   ```text
   When is the test project due? @BOT_NAME
   ```

   期望：答案使用 Friday。如果没有，请确认 `im:message.group_msg` 已授予，并已写入 `granted_scopes`。

6. 验证回复媒体处理。

   在试点群中发送一张图片。用一条带 @ 的问题回复那张图片：

   ```text
   What is in this image? @BOT_NAME
   ```

   期望：网关带着被回复的图片调用原生视觉能力完成处理。
   如果图片不可用，请检查飞书消息历史与媒体权限，以及插件媒体缓存路径。

7. 验证控制命令。

   插件命令统一命名为 `/tag`，避免与 Hermes 核心命令冲突。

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

   为兼容性，旧的 `/admin` 和 `/standing` 别名仍可能可用，但新的操作手册和测试应使用 `/tag ...`。

8. 验证管理员清除的语义。

   `/tag admin clear @BOT_NAME` 必须只清除插件存储。期望回复为：

   ```text
   cleared; send /new to reset the conversation
   ```

   发送原生 `/new` 命令来重置 Hermes 会话。只有那之后，再询问只在清除前存在的信息。机器人不应从旧的 Hermes 会话中找出答案。插件审计日志记录的是 `admin_clear`，不是 Hermes 会话重置。

## Slack 接入与线上验证

对每个启用 Slack 的配置运行以下步骤。把 `PROFILE`、`CHANNEL_ID` 和 `ADMIN_USER_ID` 替换为目标值。

1. 确认插件已启用，且生成的 Slack manifest 中包含 `/tag`。

   ```bash
   hermes --profile PROFILE plugins list --plain --no-bundled
   hermes slack manifest --write /tmp/hermes-slack-manifest.json --name "Hermes Tag"
   python docs/slack-manifest-add-tag.py /tmp/hermes-slack-manifest.json
   grep '"/tag"' /tmp/hermes-slack-manifest.json
   ```

2. 把 `/tmp/hermes-slack-manifest.json` 保存到 Slack App Manifest 中；如有提示，再重新安装应用。

3. 确认配置中已包含 Slack。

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

4. 重启，并验证两个平台都已连接。

   ```bash
   hermes --profile PROFILE gateway restart
   grep -iE "slack connected|feishu connected|Gateway running" \
     ~/.hermes/profiles/PROFILE/logs/gateway.log | tail
   ```

5. 在 Slack 测试频道中验证上下文和命令。

   ```text
   Background: the Slack test deadline is Friday.
   @Hermes Tag when is the Slack test deadline?
   /tag admin count
   ```

   期望：答案使用 Friday，回复出现在主频道，`/tag admin count` 返回 `tier0=... tier1=... standing_jobs=...`。

## 故障排查清单

- 飞书没有启动：在 Hermes 0.23.5 及以前，基础适配器是
  `plugins.platforms.feishu.adapter`；从 0.23.6 起，请确认 `feishu` 平台
  插件已启用。如果日志显示 `Failed to create adapter for platform`，
  请检查 Tag 配置和适配器错误。
- 私聊能用、群里没有反应：确认群消息包含真实的飞书 @ payload，位置在 `event.message.mentions` 下，并确认
  `bot_open_id` 与机器人匹配。
- 背景上下文被忽略：确认飞书应用权限和 `granted_scopes` 中都有 `im:message.group_msg`。
- 命令在未被 @ 时也会回复：群命令门控失效。在群里，
  `/tag ...` 必须要求 `@BOT_NAME`；只有私聊里才可以不带 @ 运行命令。
- `/tag admin clear` 之后旧信息还在：清除只删除插件数据。
  发送原生 `/new` 命令来重置 Hermes 会话。

- Slackbot 说 `/tag` 不是有效命令：在启用 `hermes-tag` 后重新生成 `hermes slack manifest`，保存到 Slack App Manifest 中，如有提示再重新安装应用。
- Slackbot 说 `/tag` 失败是因为应用没有响应：manifest 已经保存，但正在运行的 Socket Mode 匹配器已过期。请重启网关，并在对生成的 manifest 运行 `docs/slack-manifest-add-tag.py` 后确认 `/tag` 出现。

## 升级到 v0.5.1

在把 Hermes 升到 0.23.5 以上**之前**，先把 Hermes Tag 升到 0.5.1。Tag 0.5.0
在 0.23.6 及以后无法加载；那时 Hermes 会用原生适配器提供飞书服务，其中 `require_mention: false` 可能把未被 @ 的群消息放行。
不要只在这些版本上把 Tag 回退到 0.5.0：要么同时回退 Hermes，要么先设为 `require_mention: true`。任何 Hermes 版本上，都应在禁用或卸载 Tag 之前先设为 `true`。从 0.5.0 升级不需要迁移存储。

更新方式取决于 Tag 的安装方式：

- 从 git 安装（`hermes plugins install DanielLi202/hermes-tag`）：`hermes plugins update hermes-tag`。
- 用 `--ref` 固定版本：用 `--force --ref <full commit SHA of v0.5.1>` 重新安装；`update` 会保留固定版本。
- 从 Hermes 目录安装（`hermes plugins install hermes-tag`）：`hermes plugins update hermes-tag` 会安装目录固定的版本。在目录列出 0.5.1 之前，请保持 Hermes 0.23.5 或更早，或从 git 重新安装。

然后重启网关，确认 `hermes plugins list --plain --no-bundled` 显示 0.5.1。

## 从 v0.4.0 升级：一次性搬移保留数据

Hermes Tag v0.5.0 需要 Hermes >=0.22.5 且使用 Python 3.14。没有显式 `db_path` 时，
所有平台现在都把 SQLite 文件存放在 `<hermes home>/plugin-data/hermes-tag/` 下；
相匹配的 `.media` 目录跟随该路径。显式配置的 `db_path` 值不变。
**不存在自动迁移**。不做这次搬移的话，新的默认路径会打开一个空数据库。

搬移任何文件之前，先停掉目标配置的网关。记录它原来的工作目录
（v0.4.0 的相对默认路径就是在那里打开的），然后把下面的实际目录替换进去：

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

只有两次搬移都成功、且内容已核对后，才运行
`hermes --profile PROFILE gateway start`。

如果任一搬移失败，保持网关停机。如果要回退到 v0.4.0，先停掉网关，
把数据库和它的 `.media` 目录**都**搬回记录的旧工作目录，
然后再回退插件和 Hermes，最后再启动。只回退代码会在旧默认路径打开空数据库。保持显式 `db_path` 时不要搬移数据。
