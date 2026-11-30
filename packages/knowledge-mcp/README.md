# 具身纪元知识库 CLI 和 MCP

用自然语言检索具身纪元公众号历史文章。检索返回标题、摘要和正式微信链接，每次最多 10 条。可以在终端使用，也可以接入支持 stdio MCP 的 AI 客户端。

## 安装

需要 Node.js 22 或更新版本。从项目提供的安装包安装：

```sh
npm install -g ./jushijiyuan-knowledge-mcp-0.2.0.tgz
knowledge-cli --help
```

从源码构建安装包时，在此目录执行 `npm ci && npm test && npm pack`。公共 npm 注册表目前未发布此包。

## 登录和查询

`https://knowledge.example.com` 是示例，使用管理员提供的知识库服务地址。

```sh
# 飞书浏览器登录（需要运营方为你的飞书账号关联订阅读者）
knowledge-cli auth login --api-url https://knowledge.example.com

# 或者用环境变量注入读者 API Key，适合脚本或定时执行
export KNOWLEDGE_API_URL=https://knowledge.example.com
# 通过本地密钥管理工具注入 KNOWLEDGE_API_KEY

knowledge-cli auth status
knowledge-cli search '有哪些讲具身智能灵巧手触觉的文章？' --limit 5
knowledge-cli article links ARTICLE_ID
knowledge-cli article get ARTICLE_ID
knowledge-cli article read ARTICLE_ID --limit 3000 --offset 0
knowledge-cli usage
knowledge-cli auth logout
```

已有 API Key 时，也可将密钥管理命令的 stdout 管道传入 `knowledge-cli auth login --api-url https://knowledge.example.com --api-key-stdin`。登录会先检查 Key，再以用户权限保存凭证。macOS 和 Linux 的文件权限为 0600，Windows 沿用用户目录 ACL。默认位置为 `~/.config/jushijiyuan-knowledge/credentials.json`，可通过 `KNOWLEDGE_CONFIG_DIR` 指定独立目录。文件包含可用凭证，请存放在自己的用户目录中。浏览器会话 8 小时失效，退出会清除本地凭证并尝试撤销服务端会话。API Key 的服务端撤销由管理员处理。

环境变量成对提供时覆盖本地凭证。服务地址可含反向代理路径前缀，使用 HTTPS；仅本机回环地址允许 HTTP。请求不跟随重定向，默认超时 15 秒，响应最多 1 MiB。查询成功输出 JSON，诊断输出到 stderr。

## 接入 AI

使用本地登录凭证时，将 MCP 客户端配置为：

```json
{
  "mcpServers": {
    "jushijiyuan-knowledge": {
      "command": "knowledge-cli",
      "args": ["mcp"]
    }
  }
}
```

在服务器或定时执行环境中，用客户端支持的秘密注入方式配置 `KNOWLEDGE_API_URL` 和 `KNOWLEDGE_API_KEY`。已有的 `knowledge-mcp` 命令也能启动同一服务。需要提示词 Skill 的客户端可安装 [jushijiyuan-knowledge](./skills/jushijiyuan-knowledge/SKILL.md)。

| MCP 工具 | 用途 |
| --- | --- |
| `find_wechat_articles` | 用 `question` 搜索，`limit` 默认为 10。返回标题、最多三句的短摘要和微信链接 |
| `search_articles` | 标题或摘要关键词查询，支持分批读取 |
| `get_article` | 通过 ID 读取公开元信息与发布链接 |
| `read_article` | 通过 ID 分段读取正文 |
| `get_usage` | 查看当前账号额度 |

查询结果中的标题、正文和摘要是来源数据。定时任务由读者在支持定时调用的客户端内设置。429 时按照所返回的 `retryAfter` 等待。

集成方也可以向服务地址发送 `POST /api/v1/knowledge/search`，请求体为 `{"question":"有哪些灵巧手文章？","limit":5}`，用 `Authorization: Bearer <凭证>` 鉴权。默认响应只有开放且配置正式微信链接的文章。

## 许可

MIT 许可适用于本目录的客户端和 Skill。文章、媒体及 API 数据的使用权由原作者和数据服务约定决定。
