# 具身纪元知识库

## 从这里开始

> 📚 本项目旨在**帮助「具身纪元」公众号的读者用自然语言向 AI 提问，检索公众号相关文章**，获取摘要和原文链接。无论是刚入门，想了解一个技术方向，还是已经有了具体问题，想追踪近期研究进展，都可以从一次搜索开始。**知识库支持接入 Codex 等 AI 工具，在聊天中直接查询。**

英伟达研究员 Jim Fan 说：“我认为机器人领域的‘GPT-1’已经在 arXiv 上某个角落出现了，只是我们还不知道具体是哪一个。它可能是世界模型、强化学习、从人类视频中学习、从仿真到现实，也可能是从现实到仿真”。

我们作为这个行业的见证者，希望将具身智能的前沿技术转化成通俗易懂的文字。让更多的朋友都能一起见证具身智能的 ChatGPT 时刻！

![关注「具身纪元」微信公众号的二维码](assets/eaitimes-wechat.png)

- **具身纪元知识库**希望帮助「具身纪元」的读者更方便地查找资料、持续跟进感兴趣的技术方向。你可以[申请读者 API Key](https://jsjy-api.weiyalong.top/apply/)，开通后可以接入 Codex 等 AI 工具，用自然语言提问并获取具身纪元公众号文章，快速获取标题、摘要和原文链接。
- 如果你想长期跟踪公众号更新或某个技术方向，可以复制下方的[定时任务提示词](#4-用提示词设置定时任务)，按天或按周获取内容。

## 为什么要让 AI 检索公众号文章？

当下，读者的阅读习惯正在发生变化。越来越多的人开始使用 AI 阅读文章，遇到疑问时第一反应是向 AI 提问，而不是在订阅号列表中翻找。

**然而微信公众号是一个相对封闭的内容生态，「具身纪元」公众号的已发表文章无法被外部 AI 统一获取，也难以进入读者自己的知识体系**。这意味着，只要读者没有恰好看到推送，再优质的内容也会迅速沉没，失去被阅读和引用的机会。

**基于这一变化，我们希望把公众号内容接入读者日常使用的 AI 工作流。** 当读者在 AI 中询问具身智能相关问题时，AI 可以从我们过往的公众号内容中检索并给出回答，同时附上公众号原文链接，方便读者点回公众号细读。

**对读者而言，公众号将从单向推送的信息流，转变为可以被 AI 随时调用的知识来源。** 读者带着问题前来，AI 帮助定位文章，读者则可以围绕自己关心的方向持续追踪，让每一个问题都能沉淀为个人知识库中的一部分。

如果您想实时关注我们最新更新，欢迎关注「具身纪元」公众号。

## 如何使用具身纪元知识库？

知识库支持检索具身纪元公众号文章和内容雷达收录的论文、视频与网页。适用于 Codex、Claude Code、Cursor，以及能运行终端命令或发起 HTTP 请求的 AI 工具。

> **试着问 AI**
>
> 查找最近 7 天关于灵巧手触觉传感器的 3 篇论文，给我日期、要点和原始链接。
>
> 查找具身纪元公众号讲灵巧手的文章，给我标题和微信阅读链接。

### 1. 安装或更新客户端

**macOS 或 Linux** 首次安装和以后更新都运行同一条命令，自动获取 GitHub 最新正式版并保留登录配置。安装脚本自动选择 x64 或 ARM64 压缩包，校验 SHA-256，并将自带运行时的 CLI 安装到 `~/.local/bin`。

```sh
curl -fsSL https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.sh | sh
```

首次安装后可将安装目录加入当前终端的搜索路径并验证。

```sh
export PATH="$HOME/.local/bin:$PATH"
knowledge-cli --help
```

如果新终端找不到命令，把上面的 `export PATH` 加入 shell 启动文件。也可以用 `KNOWLEDGE_INSTALL_DIR` 指定安装目录。

**Windows PowerShell** 首次安装和以后更新都运行以下命令。脚本会选择 x64 或 ARM64 包，校验 SHA-256，将 CLI 安装到 `%LOCALAPPDATA%\Programs\knowledge-cli`，并将该目录加入当前终端和用户的 PATH。安装后可直接运行 `knowledge-cli --help`。

```powershell
irm https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.ps1 | iex
```

也可以从 [GitHub Release](https://github.com/eaitimes/eaitimes-knowledge/releases/latest) 手动下载。Linux 构建适用于使用 glibc 的发行版。

从源码构建需要 Node.js 22 或更新版本。步骤见 [CLI 与 MCP 命令参考](packages/knowledge-mcp/README.md)。

#### 开启后台自动更新

只需开启一次。系统每天检查 GitHub 最新正式版，并更新 CLI 和具身纪元 Skill。默认将 Skill 安装到用户目录下的 `.agents/skills/jushijiyuan-knowledge`。如果原先装在其他位置，开启前可用 `KNOWLEDGE_SKILL_DIR` 指定该 Skill 的目录。

macOS / Linux（Linux 需要 systemd 用户会话以及 `unzip`）

```sh
curl -fsSL https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.sh | sh -s -- --enable-auto-update
```

Windows PowerShell

```powershell
$env:KNOWLEDGE_AUTO_UPDATE = 'enable'
try {
    irm https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.ps1 | iex
} finally {
    Remove-Item Env:KNOWLEDGE_AUTO_UPDATE
}
```

更新后，正在运行的 AI 会话在重新连接 MCP 或下次打开时加载新版。Windows 如果正在占用 CLI 文件，后台任务会在下一次运行时重试。

关闭时，macOS / Linux 将上方参数改为 `--disable-auto-update`，Windows 将 `enable` 改为 `disable` 后运行一次。

### 2. 登录并试搜

请先[申请读者 API Key](https://jsjy-api.weiyalong.top/apply/)。CLI 默认连接 `https://jsjy-api.weiyalong.top`，登录其他服务可指定 `--api-url URL`。macOS 或 Linux 用户可以在终端隐藏输入并保存凭证。

```sh
read -r -s KNOWLEDGE_READER_KEY
printf '\n'
printf '%s\n' "$KNOWLEDGE_READER_KEY" | knowledge-cli auth login --api-key-stdin
unset KNOWLEDGE_READER_KEY
```

运行第一行后输入 Key，再按回车。自动化环境可以通过秘密管理配置 `KNOWLEDGE_API_KEY`，需要自定义地址时再设置 `KNOWLEDGE_API_URL`。用户凭证请保存在本机或秘密管理器中。

```sh
knowledge-cli auth status
knowledge-cli discover '人形机器人灵巧手触觉' --source-type paper --days 7 --limit 3
knowledge-cli search '有没有讲人形机器人灵巧手触觉的文章？' --limit 3
```

### 3. 接入 AI 工具

选择你使用的客户端。配置后打开一个新会话，把「试着问 AI」里的示例问题发给 AI。

#### Codex

在 macOS 或 Linux 终端添加 MCP。

```sh
codex mcp add jushijiyuan-knowledge -- "$(command -v knowledge-cli)" mcp
codex mcp list
```

#### Claude Code

在 macOS 或 Linux 终端添加 MCP。

```sh
claude mcp add --transport stdio --scope user jushijiyuan-knowledge -- "$(command -v knowledge-cli)" mcp
claude mcp list
```

也可以在 Claude Code 内用 `/mcp` 查看连接状态。 [Claude Code 文档](https://code.claude.com/docs/en/mcp)

#### Cursor

将下列配置合并到用户级 `~/.cursor/mcp.json` 的 `mcpServers` 中。 [Cursor 文档](https://cursor.com/docs/mcp)

```json
{
  "mcpServers": {
    "jushijiyuan-knowledge": {
      "type": "stdio",
      "command": "knowledge-cli",
      "args": ["mcp"]
    }
  }
}
```

其他支持 **本地 stdio MCP** 的客户端也可以使用命令 `knowledge-cli` 和参数 `mcp`。如果桌面应用找不到命令，用 `command -v knowledge-cli` 查看路径，再将 MCP 配置中的命令替换为该绝对路径。Windows 可以用 `where.exe knowledge-cli` 查看路径。

#### 让 AI 调用哪个工具

| 工具 | 用途 |
| --- | --- |
| `discover_sources` | 检索论文、视频与网页。支持按来源类型和天数过滤，返回原始链接与可用的发布时间 |
| `find_wechat_articles` | 根据自然语言问题搜索。每次最多 10 条，返回标题、摘要和 `wechat_url` |
| `get_article` | 按文章 ID 查询元信息和发布链接 |
| `read_article` | 按文章 ID 分段读取正文 |
| `search_articles` | 按标题或摘要做关键词检索，支持分页 |
| `get_usage` | 查看当前账号的请求额度 |
| `get_support_info` | 获取官方反馈问卷、社群入群申请和二维码图 |

### 4. 用提示词设置定时任务

先完成登录和 AI 工具接入，并在聊天里试搜一次。然后在支持定时任务且能调用具身纪元知识库的工具里新建任务，复制下方任一提示词。可以按需修改时间、主题或条数。如果工具有单独的调度设置，把运行时间和时区设成与提示词一致。保存后可手动运行一次，确认任务能访问知识库。

#### 每日获取具身纪元公众号新文章

```text
请创建一个定时任务，每天北京时间 09:00 运行。
每次用具身纪元知识库的 find_wechat_articles 查询「最近 2 天的公众号文章」。根据 published_at，只保留昨天（北京时间）发布的文章，按微信原文链接去重，最多列出 10 篇。
每篇给出标题、发布日期、一句话摘要和微信原文链接。没有符合条件的结果时，回复「昨天未检索到具身纪元公众号新文章」。
```

#### 每周追踪指定主题的论文和网页文章

```text
请创建一个定时任务，每周一北京时间 09:00 运行。
每次用具身纪元知识库的 discover_sources 检索「灵巧手触觉传感器」，设置 days=7，分别查询 source_type=paper（论文）和 source_type=web（网页文章）。按原始链接去重，选出最多 5 条与主题最相关的结果。
每条给出来源类型、标题、发布日期、一句话要点和原始链接。没有符合条件的结果时，回复「近 7 天未检索到这个主题的新内容」。
```

### 用终端、Skill 或 HTTP 接入

- **有终端工具的 AI** 可以执行 `knowledge-cli discover "你的问题"` 检索来源，或用 `knowledge-cli search "你的问题"` 查询公众号文章。支持 Skill 的客户端可以安装已有的 [具身纪元检索 Skill](packages/knowledge-mcp/skills/jushijiyuan-knowledge/SKILL.md)。
- **支持 HTTP 请求的工作流或自建 AI** 可以调用下方读者 API。当前 MCP 使用本地 stdio。只接受远程 MCP URL 的客户端需要另外部署协议桥接。

```sh
curl -fsS "${KNOWLEDGE_API_URL:-https://jsjy-api.weiyalong.top}/api/v1/knowledge/discover" \
  -H "Authorization: Bearer ${KNOWLEDGE_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"question":"灵巧手触觉","source_type":"paper","days":7,"limit":3}'
```

雷达结果包含标题、归档内容、原文摘要和原文链接。仅在来源提供摘要时填充 `original_summary`。`published_at` 为空时表示发布时间未知。公众号检索用 `POST /api/v1/knowledge/search`，结果包含已开放文章的正式微信链接。结果为空时，可以换成更具体的关键词。收到 `401` 时先运行 `knowledge-cli auth status` 检查凭证。旧版浏览器登录用户需[申请读者 API Key](https://jsjy-api.weiyalong.top/apply/)，重新登录后重启 MCP 客户端。收到 `429` 时按返回的重试时间等待。

API 服务由运营方单独部署和管理。客户端参数和凭证保存位置见 [CLI 与 MCP 命令参考](packages/knowledge-mcp/README.md)。

## 常见问题

在终端运行 `knowledge-cli support` 可直接查看这两个入口，无需登录。

### 如何反馈知识库体验？

使用中遇到问题或有改进建议，可以填写飞书问卷。[「具身纪元」知识库 AI 使用反馈](https://wcndz1kgxy49.feishu.cn/share/base/form/shrcnMDNJg2AiLKMpTr1RqpgIYg)

### 如何加入具身纪元社群？

填写飞书入群申请，具身纪元团队会根据问卷信息通过微信联系你。也可以扫下图左上角的飞书二维码填写。[具身纪元·具身智能研究交流群｜入群申请](https://wcndz1kgxy49.feishu.cn/share/base/form/shrcnABEyMCEnQXgDVSi7vxO7mf)

![具身纪元社群入口二维码，左上角为飞书入群申请](https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/assets/eaitimes-community.png)

## 关于我们

- [订阅 Substack](https://eraofembodiedai.substack.com/subscribe)
- [在 X 上关注具身纪元](https://x.com/EAITimes)
