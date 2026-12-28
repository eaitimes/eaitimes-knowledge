## 更新内容

- 新增 `knowledge-cli support`，无需登录即可查询官方反馈问卷、社群入群申请和二维码图片地址。
- MCP 新增 `get_support_info`，供 AI 回答知识库反馈和社群入群问题。
- 新版 Skill 增加定时订阅、加入社群和反馈体验的对话示例。可从附件下载 Skill ZIP 并按客户端的方式安装。

## 安装或更新

macOS / Linux：

```sh
curl -fsSL https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.sh | sh
```

Windows PowerShell：

```powershell
irm https://raw.githubusercontent.com/eaitimes/eaitimes-knowledge/main/scripts/install.ps1 | iex
```

更新后运行 `knowledge-cli support` 检查入口。使用 MCP 时，重启 AI 客户端或重新连接 MCP。

手动安装时，请按系统和架构下载压缩包。Linux 需要兼容的 glibc。若 ARM64 环境提示缺少 `libatomic.so.1`，Debian / Ubuntu 可安装 `libatomic1`。macOS 包采用临时签名，Windows 包未签名。下载校验值见 `SHA256SUMS.txt`。
