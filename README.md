# 具身纪元知识库

将具身纪元文章检索作为独立服务部署。API 使用现有 SQL 数据库和文章快照目录，Redis 负责读者配额和飞书登录会话。读者可以使用 CLI、stdio MCP 或 HTTP API 查询，并获取已绑定的正式微信文章链接。

## 独立部署

1. 准备已迁移的业务数据库。使用 MySQL 时，为本服务创建只读账号，给 `knowledge_articles`、`knowledge_consumers`、`knowledge_api_keys` 授予 `SELECT`。需要查询原始来源记录时，还需给 `source_contents` 授予 `SELECT`。知识库表由内容生产项目维护。
2. 准备与数据库对应的文章 artifact 目录。详情检索读取 SQL 中的元信息，正文读取该目录中的快照。容器进程以 UID 10001 运行，需要相应的文件和目录读取权限。
3. 在此目录执行以下命令，并在启动前配置自己的 `.env`。

```sh
umask 077
cp .env.example .env
# 配置数据库连接、快照目录以及挂载路径。
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:18011/readyz
```

- **连接 MySQL**时，将 `KNOWLEDGE_DB_URL` 设为容器可访问的 `mysql+aiomysql://...` DSN。若密码含 URL 保留字符，按 URL 规则编码。将 `KNOWLEDGE_DATA_DIR` 指向宿主机 artifact 根目录，并设 `KNOWLEDGE_ARTIFACT_DIR=/data`。对部署主机上的 MySQL，可按 Docker 网络配置使用宿主机可达地址。
- **读取 SQLite 快照**时，可将数据库的一致性备份放在 `./data/knowledge.db`，将相应 artifact 放在 `./data/artifacts`。若来源开启 WAL，使用 SQLite 的备份功能生成一致副本。示例使用 `mode=ro&immutable=1` 打开静态副本，避免依赖 WAL 辅助文件。更新副本时先停止 API，替换成新的备份再启动。
- **端口**默认为本机 `127.0.0.1:18011`，可通过 `KNOWLEDGE_PORT` 调整。
- **配额**默认使用 Compose 自带的 Redis。多实例共享账户配额时让各实例指向同一 Redis。沿用旧读者的配额和会话时，配置为原 Redis 实例及 DB 编号。新 Redis 实例会使用独立的额度和会话记录。
- **健康探针**中，`/healthz` 检查进程，`/readyz` 检查数据库表与 Redis。单独停止本栈可执行 `docker compose down`，Redis 的命名卷会保留。

使用宿主机 Python 3.12 和 Redis 时，也可通过以下命令启动。由部署环境注入 `KNOWLEDGE_DB_URL`、`KNOWLEDGE_ARTIFACT_DIR` 及其他必要变量。

```sh
uv sync --frozen
uv run uvicorn knowledge_api.main:app --host 127.0.0.1 --port 18011 --no-access-log
```

## 查看数据库内容

读者和运维接口均使用 Bearer 认证。读者使用原知识库签发的 API Key 或飞书会话，可检索已开放的文章。运营人员在独立 API 配置 `KNOWLEDGE_ADMIN_TOKEN` 后，可通过运维接口查看更多数据。

| 方法及路径 | 用途 |
| --- | --- |
| `POST /api/v1/knowledge/search` | 从已开放文章检索标题、摘要及正式微信链接，最多 10 条 |
| `GET /api/v1/knowledge/articles` | 按标题或摘要查找已开放文章 |
| `GET /api/v1/knowledge/articles/{id}` | 查看文章和发布链接 |
| `GET /api/v1/knowledge/articles/{id}/content` | 分段读取文章正文 |
| `GET /api/v1/knowledge/usage` | 查询账户配额 |
| `GET /api/v1/dashboard/knowledge/articles` | 运维查看知识库快照，包括私有快照 |
| `GET /api/v1/dashboard/knowledge/articles/{id}` | 运维查看快照详情 |
| `GET /api/v1/dashboard/knowledge/articles/{id}/content` | 运维读取快照正文 |
| `GET /api/v1/dashboard/knowledge/consumers` | 运维查看读者账号与额度，不含密钥 |
| `GET /api/v1/dashboard/knowledge/sources` | 运维分页查看原始来源，可按搜索词或来源类型筛选 |
| `GET /api/v1/dashboard/knowledge/sources/{source_id}` | 运维查看来源详情和正文片段 |

注入本服务的 `KNOWLEDGE_ADMIN_TOKEN` 环境变量后，可以用下列命令查看快照。

```sh
curl -fsS -H "Authorization: Bearer ${KNOWLEDGE_ADMIN_TOKEN}" \
  'http://127.0.0.1:18011/api/v1/dashboard/knowledge/articles?limit=10'
```

内容审核、读者开户和 API Key 发放继续经由原内容生产项目的知识库管理接口。独立服务读同一批已审核的知识库数据，运行时只读访问业务库。Redis 继续承担配额计数和会话写入。缺少 `source_contents` 时，原始来源接口返回 503，知识库查询仍可使用。

## 飞书登录和反向代理

默认可以用读者 API Key。启用浏览器飞书登录时配置 `KNOWLEDGE_CLI_PUBLIC_URL`、`KNOWLEDGE_CLI_LARK_CONSUMERS`、`LARK_APP_ID` 和 `LARK_APP_SECRET`。映射格式为 `{"ou_example":"consumer-id"}`，将飞书 open_id 绑定到现有读者账号。在飞书应用登记 `https://<你的服务域名>/api/v1/knowledge/auth/callback`，若服务有反向代理路径前缀，回调 URL 也需保留该前缀。

公网入口通过 HTTPS 反向代理转发 `/api/v1/knowledge/`，将 `/api/v1/dashboard/knowledge/` 留在管理网络。登录端点每次操作会访问 Redis，可按来源 IP 限流。代理访问日志应省略登录回调的查询串和请求凭证。

## CLI 与 MCP

客户端使用 Node.js 22 或更新版本。在 `packages/knowledge-mcp` 中运行以下命令构建 npm 包。

```sh
cd packages/knowledge-mcp
npm ci
npm test
npm pack
npm install -g ./jushijiyuan-knowledge-mcp-0.2.0.tgz
```

将客户端连接到部署地址，使用 `knowledge-cli auth login --api-url <地址>` 登录，或按客户端文档设置 API Key。MCP 使用 `knowledge-cli mcp` 启动，供支持 stdio MCP 的 AI 调用。详细用法见 [CLI 和 MCP 文档](packages/knowledge-mcp/README.md)。
