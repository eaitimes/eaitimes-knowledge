# 具身纪元知识库

让 AI 检索具身纪元公众号的历史文章，返回标题、摘要和正式微信链接。适用于 Codex、Claude Code、Cursor，以及能运行终端命令或发起 HTTP 请求的 AI 工具。

> **试着问 AI**
>
> 请用具身纪元知识库找 3 篇讲灵巧手触觉传感器的文章，按相关度给我标题、一句话摘要和微信阅读链接。

## 1. 安装客户端

在运行 AI 工具的电脑上安装 **Node.js 22 或更新版本**，然后从本仓库构建 npm 安装包。

```sh
git clone https://github.com/eaitimes/eaitimes-knowledge.git
cd eaitimes-knowledge/packages/knowledge-mcp
npm ci
npm pack
npm install -g ./jushijiyuan-knowledge-mcp-0.2.0.tgz
knowledge-cli --help
```

如果已拿到维护者提供的 `.tgz`，可以直接执行最后两行。当前通过源码和安装包分发。

## 2. 登录并试搜

向运营方获取 **知识库服务地址**，以及**读者 API Key**，或请运营方为你的**飞书账号**开通访问。下面的 `https://knowledge.example.com` 是示例，请替换成实际地址。

**飞书登录**会打开浏览器。登录后，同一系统用户运行的 MCP 客户端可直接使用这次登录。

```sh
knowledge-cli auth login --api-url https://knowledge.example.com
```

**API Key 登录**适合脚本和定时任务。macOS 或 Linux 用户可在终端隐藏输入并保存凭证：

```sh
read -r -s KNOWLEDGE_READER_KEY
printf '\n'
printf '%s\n' "$KNOWLEDGE_READER_KEY" | knowledge-cli auth login \
  --api-url https://knowledge.example.com --api-key-stdin
unset KNOWLEDGE_READER_KEY
```

运行第一行后输入 Key，再按回车。自动化环境可以通过秘密管理配置 `KNOWLEDGE_API_URL` 和 `KNOWLEDGE_API_KEY`。用户凭证请保存在本机或秘密管理器中。

```sh
knowledge-cli auth status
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
| `find_wechat_articles` | 根据自然语言问题搜索。每次最多 10 条，返回标题、摘要和 `wechat_url` |
| `get_article` | 按文章 ID 查询元信息和发布链接 |
| `read_article` | 按文章 ID 分段读取正文 |
| `search_articles` | 按标题或摘要做关键词检索，支持分页 |
| `get_usage` | 查看当前账号的请求额度 |

## 用终端、Skill 或 HTTP 接入

- **有终端工具的 AI** 可以直接执行 `knowledge-cli search "你的问题" --limit 5` 并读取 JSON。支持 Skill 的客户端可以安装已有的 [具身纪元检索 Skill](packages/knowledge-mcp/skills/jushijiyuan-knowledge/SKILL.md)。
- **支持 HTTP 请求的工作流或自建 AI** 可以调用下方读者 API。当前 MCP 使用本地 stdio。只接受远程 MCP URL 的客户端需要另外部署协议桥接。

```sh
curl -fsS "${KNOWLEDGE_API_URL%/}/api/v1/knowledge/search" \
  -H "Authorization: Bearer ${KNOWLEDGE_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"question":"有哪些讲灵巧手触觉的文章？","limit":3}'
```

搜索结果限定为已开放、已绑定正式微信链接的文章。结果为空时，可以换成更具体的关键词。收到 `401` 时先运行 `knowledge-cli auth status` 检查凭证。飞书会话有效期为 8 小时，重新登录后可重启 MCP 客户端。收到 `429` 时按返回的重试时间等待。

[部署与运维说明](docs/deployment.md) · [CLI 与 MCP 命令参考](packages/knowledge-mcp/README.md)
