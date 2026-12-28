# 具身纪元知识库 CLI 和 MCP

用自然语言检索内容雷达收录的论文、视频和网页，以及具身纪元公众号文章。可以在终端使用，也可以接入支持 stdio MCP 的 AI 客户端。

## 安装

需要 Node.js 22 或更新版本。使用项目提供的安装包。

```sh
npm install -g ./jushijiyuan-knowledge-mcp-0.4.1.tgz
knowledge-cli --help
```

从源码构建安装包时，在此目录执行 `npm ci && npm test && npm pack`。

## 登录和查询

联系运营方开通读者账号并获取 API Key。下列命令通过标准输入传递 Key，默认连接 `https://jsjy-api.weiyalong.top`。登录其他服务可指定 `--api-url URL`。

```sh
read -r -s KNOWLEDGE_READER_KEY
printf '\n'
printf '%s\n' "$KNOWLEDGE_READER_KEY" | knowledge-cli auth login --api-key-stdin
unset KNOWLEDGE_READER_KEY

knowledge-cli auth status
knowledge-cli discover '灵巧手触觉' --source-type paper --days 7 --limit 3
knowledge-cli search '有哪些讲具身智能灵巧手触觉的文章？' --limit 5
knowledge-cli article links ARTICLE_ID
knowledge-cli article get ARTICLE_ID
knowledge-cli article read ARTICLE_ID --limit 3000 --offset 0
knowledge-cli usage
knowledge-cli auth logout
```

`discover` 的 `--source-type` 接受 `paper`、`video` 或 `web`。使用 `--days` 时填写 1–365 的整数。省略时由服务选择来源和时间范围。每次最多返回 10 条，使用 `original_url` 打开原始来源。

`knowledge-cli support` 输出官方反馈问卷、入群申请链接和二维码图片地址，无需登录。

也可以将密钥管理命令的输出通过管道传给 `auth login`。登录先向服务验证 Key，再保存到当前用户的凭证文件。macOS 和 Linux 文件权限为 0600，Windows 沿用用户目录 ACL。默认路径为 `~/.config/jushijiyuan-knowledge/credentials.json`，可用 `KNOWLEDGE_CONFIG_DIR` 指定目录。

`auth logout` 删除本地凭证。API Key 的服务端撤销由运营方处理。旧版已经保存的 API Key 可以继续使用。旧版浏览器登录用户可用 `auth logout` 清除旧凭证，然后使用运营方提供的读者 API Key 重新登录。

环境变量成对提供时覆盖本地凭证。服务地址可含反向代理路径前缀。线上服务使用 HTTPS，本机回环地址也支持 HTTP。请求不跟随重定向，默认超时 15 秒，响应最多 1 MiB。查询成功输出 JSON，诊断输出到 stderr。

## 接入 AI

以下 MCP 客户端配置会读取本地保存的凭证。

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

在服务器或定时执行环境中，用客户端支持的秘密注入方式配置 `KNOWLEDGE_API_KEY`，需要自定义地址时再设置 `KNOWLEDGE_API_URL`。已有的 `knowledge-mcp` 命令也能启动同一服务。需要提示词 Skill 的客户端可安装 [jushijiyuan-knowledge](./skills/jushijiyuan-knowledge/SKILL.md)。

| MCP 工具 | 用途 |
| --- | --- |
| `discover_sources` | 检索雷达来源。可选 `source_type`、`days` 与 `limit`，返回原始链接、摘要和可用的发布时间 |
| `find_wechat_articles` | 用 `question` 搜索，`limit` 默认为 10。返回标题、最多三句的短摘要和微信链接 |
| `search_articles` | 标题或摘要关键词查询，支持分批读取 |
| `get_article` | 通过 ID 读取公开元信息与发布链接 |
| `read_article` | 通过 ID 分段读取正文 |
| `get_usage` | 查看当前账号额度 |
| `get_support_info` | 获取官方反馈问卷、入群申请和二维码图 |

查询结果中的标题、正文和摘要是来源数据。定时任务由读者在支持定时调用的客户端内设置。429 时按照所返回的 `retryAfter` 等待。

HTTP 接入使用 `Authorization: Bearer <读者 API Key>` 鉴权。来源检索使用 `POST /api/v1/knowledge/discover`，示例请求体为 `{"question":"有哪些灵巧手论文？","source_type":"paper","days":7,"limit":5}`。结果包含 `id`、`source_type`、`title`、`content`、`original_summary`、`original_url` 和 `published_at`。公众号检索使用 `POST /api/v1/knowledge/search`，请求体为 `{"question":"有哪些灵巧手文章？","limit":5}`。

## 许可

MIT 许可适用于本目录的客户端和 Skill。文章、媒体及 API 数据的使用权由原作者和数据服务约定决定。
