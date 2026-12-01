# 具身纪元知识库

让 AI 检索具身纪元公众号文章和内容雷达收录的论文、视频与网页。适用于 Codex、Claude Code、Cursor，以及能运行终端命令或发起 HTTP 请求的 AI 工具。

> **试着问 AI**
>
> 查找最近 7 天关于灵巧手触觉传感器的 3 篇论文，给我日期、要点和原始链接。
>
> 查找具身纪元公众号讲灵巧手的文章，给我标题和微信阅读链接。

## 1. 安装或更新客户端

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

## 2. 登录并试搜

请联系运营方开通读者账号，获取 **读者 API Key**。CLI 默认连接 `https://jsjy-api.weiyalong.top`，登录其他服务可指定 `--api-url URL`。macOS 或 Linux 用户可以在终端隐藏输入并保存凭证。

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

## 3. 接入 AI 工具

选择你使用的客户端。配置后打开一个新会话，把开头的示例问题发给 AI。

### Codex

在 macOS 或 Linux 终端添加 MCP。

```sh
codex mcp add jushijiyuan-knowledge -- "$(command -v knowledge-cli)" mcp
codex mcp list
```

### Claude Code

在 macOS 或 Linux 终端添加 MCP。

```sh
claude mcp add --transport stdio --scope user jushijiyuan-knowledge -- "$(command -v knowledge-cli)" mcp
claude mcp list
```

也可以在 Claude Code 内用 `/mcp` 查看连接状态。 [Claude Code 文档](https://code.claude.com/docs/en/mcp)

### Cursor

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

### 让 AI 调用哪个工具

| 工具 | 用途 |
| --- | --- |
| `discover_sources` | 检索论文、视频与网页。支持按来源类型和天数过滤，返回原始链接与可用的发布时间 |
| `find_wechat_articles` | 根据自然语言问题搜索。每次最多 10 条，返回标题、摘要和 `wechat_url` |
| `get_article` | 按文章 ID 查询元信息和发布链接 |
| `read_article` | 按文章 ID 分段读取正文 |
| `search_articles` | 按标题或摘要做关键词检索，支持分页 |
| `get_usage` | 查看当前账号的请求额度 |

## 用终端、Skill 或 HTTP 接入

- **有终端工具的 AI** 可以执行 `knowledge-cli discover "你的问题"` 检索来源，或用 `knowledge-cli search "你的问题"` 查询公众号文章。支持 Skill 的客户端可以安装已有的 [具身纪元检索 Skill](packages/knowledge-mcp/skills/jushijiyuan-knowledge/SKILL.md)。
- **支持 HTTP 请求的工作流或自建 AI** 可以调用下方读者 API。当前 MCP 使用本地 stdio。只接受远程 MCP URL 的客户端需要另外部署协议桥接。

```sh
curl -fsS "${KNOWLEDGE_API_URL:-https://jsjy-api.weiyalong.top}/api/v1/knowledge/discover" \
  -H "Authorization: Bearer ${KNOWLEDGE_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"question":"灵巧手触觉","source_type":"paper","days":7,"limit":3}'
```

雷达结果包含标题、归档内容、原文摘要和原文链接。仅在来源提供摘要时填充 `original_summary`。`published_at` 为空时表示发布时间未知。公众号检索用 `POST /api/v1/knowledge/search`，结果包含已开放文章的正式微信链接。结果为空时，可以换成更具体的关键词。收到 `401` 时先运行 `knowledge-cli auth status` 检查凭证。旧版浏览器登录用户需向运营方领取读者 API Key，重新登录后重启 MCP 客户端。收到 `429` 时按返回的重试时间等待。

API 服务由运营方单独部署和管理。客户端参数和凭证保存位置见 [CLI 与 MCP 命令参考](packages/knowledge-mcp/README.md)。
