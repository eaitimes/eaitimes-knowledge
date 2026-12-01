具身纪元知识库 CLI v0.4.0。下载与系统和芯片架构匹配的压缩包，解压后运行 `knowledge-cli --help`。Windows 文件名为 `knowledge-cli.exe`。可执行文件已内置运行时。

向运营方领取服务地址和读者 API Key，然后运行 `knowledge-cli auth login --api-url URL --api-key-stdin`，通过标准输入传入 Key。MCP 客户端使用解压后的可执行文件路径和参数 `mcp`。

- Linux 构建使用 Ubuntu 22.04（x64）或 Ubuntu 24.04（arm64），需要兼容的 glibc。
- macOS 构建使用临时签名，未经过 Apple 公证。Windows 构建未进行 Authenticode 签名。系统可能显示安全提示。
- `SHA256SUMS.txt` 提供各压缩包的校验值。

[完整 CLI 与 MCP 使用说明](https://github.com/eaitimes/eaitimes-knowledge/tree/v0.4.0/packages/knowledge-mcp)
