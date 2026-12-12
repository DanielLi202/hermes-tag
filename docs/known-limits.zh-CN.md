# 已知限制（飞书平台 & hermes-agent 核心）

Hermes Tag 运行在飞书开放平台（OpenAPI）与 hermes-agent 网关之上。用户经常遇到、并被归咎于基于这套技术栈构建的机器人的若干限制，其实**不是本插件能修的**。这一页能让你在一分钟内判断出撞到的是谁的限制，以及该怎么处理。

快速自查：

| 症状 | 可能原因 | 章节 |
| --- | --- | --- |
| 某平台一直不可用，日志出现 `Failed to create adapter for platform` | 已启用的 Tag 适配器未能启动 | [适配器启动](#适配器启动) |
| 机器人会回复 @ 提及，却好像看不见群里的其他消息 | 缺少 `im:message.group_msg` | [敏感权限](#敏感权限) |
| 运行第二个网关或 worker 时机器人挂掉 / 重启 | 每个 App ID 只能有一条 WebSocket | [连接](#连接) |
| 在 feishu.cn 可用，在 Lark 国际版却毫无反应 | Lark 国际版没有 WS 长连接 | [连接](#连接) |
| 负载高时回复被间歇性丢弃，日志出现 429 | 发送频率限制 | [频率限制](#频率限制) |
| 大文件 / 视频始终收不到 | 30 MB 媒体上限 | [媒体](#媒体) |
| 无法把机器人加入公司群 | 个人版与企业版飞书的区别 | [账户类型](#账户类型) |

## 适配器启动

如果 `<platform>_tag.enabled: true` 但 Tag 无法启动，对应平台会保持不可用，而不会启动原生适配器。请修复报告的错误，或者把 Tag 的 `enabled: false`，并将平台的 `require_mention: true` 设上。在禁用或移除插件之前，也应先设为 `require_mention: true`。关于拆分后的飞书或钉钉适配器，见[平台插件安装与升级说明](../after-install.md#upgrading-to-v051)。

## 连接

- **每个 App ID 只能有一条存活的 WebSocket 长连接。** 飞书允许每个应用只保持一条 WS 长连接。运行多个网关 worker（或两个网关使用同一个 App ID）会让它们争抢这条连接并一起崩溃（[hermes-agent #18693](https://github.com/NousResearch/hermes-agent/issues/18693)）。每个飞书应用只运行一个网关。
- **WS 断开会重启整个 hermes 网关**，而不只是重连适配器——这是 hermes-agent 核心的行为（[#31386](https://github.com/NousResearch/hermes-agent/issues/31386)、[#10202](https://github.com/NousResearch/hermes-agent/issues/10202)）；请用 launchd/systemd 之类的方式托管网关，让重启自动完成。
- **Lark 国际版没有 WebSocket 长连接。** 跨地区部署必须使用 webhook 模式，这意味着需要一个公网可达的端点或隧道（[openclaw #48949](https://github.com/openclaw/openclaw/issues/48949)）。

## 频率限制

- 机器人消息发送有上限：**每个机器人每个租户 5 QPS、每分钟 100 条消息**，而且该上限**无法自行提高**（只有飞书能调整）——见官方[频控文档](https://open.feishu.cn/document/server-docs/api-call-guide/frequency-control)。扇出式回复、重试循环，以及靠编辑消息实现的伪流式输出都会消耗这个额度；429 响应意味着消息被丢弃或延迟。
- 消息编辑（hermes 核心的伪流式输出会用到）对单条消息还有进一步限制（[hermes-agent #16084](https://github.com/NousResearch/hermes-agent/issues/16084)）。

## 媒体

- 消息媒体有 **30 MB 上限**；更大的文件永远不会送达（[openclaw 飞书文档](https://docs.openclaw.ai/channels/feishu)也记录了同样的上限）。
- 语音消息需要发送端做 Ogg/Opus 转码（ffmpeg）；没有转码时，语音会退化为普通文件附件。本插件对媒体*接收*的处理受 Tier-0 缓冲限制——隐私 / 保留策略见 README 中的说明。

## 账户类型

- **个人版飞书与企业版飞书是两个独立体系**：个人账号上的机器人无法加入企业租户的群，反之亦然（[飞书官方文章](https://www.feishu.cn/content/article/7613321214802643921)）。请在你的群所在的租户中创建应用。

## 敏感权限

- Tier-0 全群上下文依赖敏感权限 **`im:message.group_msg`**。没有它，飞书根本不会投递未被 @ 的群消息——机器人不是坏了，而是因为权限而“看不见”。自 v0.4.0 起，插件首次使用时会实时向你的应用核验该权限；当配置声称拥有某权限而应用实际没有时，会私信已配置的管理员；`/tag status` 会通过 `capability_check=ok|mismatch|upgrade_available|unknown` 显示核验结果。
- 本插件**不需要** `contact:user.employee_id:readonly`；发送者身份无论如何都会被规范化为应用作用域内的 `open_id`（见 CHANGELOG v0.4.0）。

## 本插件明确不做的范围

交互式卡片渲染、原生 CardKit 流式输出、以及 markdown 表格卡片都属于飞书 CardKit/API 的范畴，以及 hermes-agent 核心的渲染决策——本插件刻意只做上下文 / 记忆层。定位说明见 [docs/design/feishu-pain-points-research.md](design/feishu-pain-points-research.md)。

## Slack 原生斜杠命令

Slack 限制一个应用清单最多只能有 50 条斜杠命令。在命令较多的安装中，原生 `/tag` 可能被截断。请改用频道里的 `@bot /tag ...`；消息处理器不受影响。
