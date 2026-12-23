# Codex Switch v0.2.2

**切换服务商交互全面优化：** 在列表内直接单选并在卡片底部确认，新增右键“切换到 ▸”快捷菜单、切换后就近“撤销”条，以及 `config.toml` 保存后自动刷新。

[下载 Windows x64 版](https://github.com/EwwwzhI/codex-switch/releases/download/v0.2.2/codex-provider-switcher-v0.2.2-windows-x64.zip) · [SHA-256 校验文件](https://github.com/EwwwzhI/codex-switch/releases/download/v0.2.2/SHA256SUMS.txt) · [图文指南](https://github.com/EwwwzhI/codex-switch/blob/v0.2.2/docs/guide.md)

## 主要更新

- **列表内单选 + 卡片内确认。** 点击服务商只选中不弹窗，卡片底部实时展示变更摘要与跳过条数；批量勾选时每行右侧显示“N 条在用”。离线且无隐藏勾选时点击主按钮直接完成备份与切换，也可随时点“查看明细”核对逐条清单；Codex 运行中或含隐藏勾选时仍自动弹窗二次确认。
- **单服务商引导 + 配置自动刷新。** 只剩一个已配置服务商时，提供“打开 config.toml”和“复制配置模板”按钮（只含环境变量名，不含密钥）。保存 `config.toml` 后自动重新读取，无需手动按 `F5`。
- **历史未配置服务商可见不可误选。** 会话中出现过但未在 `config.toml` 中配置的服务商以灰色“未配置”项展示，方便核对来源且防止误切。
- **右键快捷切换 + 就近撤销条。** 右键单个会话、已勾选会话或项目文件夹即可通过“切换到 ▸”子菜单直接切换；切换完成后底部弹出非阻塞提示条，10 秒内可一键“撤销”恢复原状。

## 从旧版升级

1. 在旧版主窗口按 `Ctrl+Q` 完全退出（默认点 × 会收起到托盘）。
2. 下载 Windows x64 压缩包，核对 SHA-256 后完整解压到固定目录，双击 **Codex Switch.exe** 即可运行，无需安装 Python。程序未签名，Windows 可能提示“未知发布者”。
3. 如需更新桌面快捷方式，在解压目录打开 PowerShell 运行 `.\install-shortcut.ps1`。原有关闭偏好和“隐藏缺失”设置会保留，命令行仍使用 `codex-provider.exe`。

切换或恢复前，请先保存工作并退出 Codex、CLI 和编辑器扩展后端。工具会在切换前自动备份。若会话已有新消息，恢复时会拒绝覆盖。首次使用建议先验证一条测试会话。

[查看验收报告](https://github.com/EwwwzhI/codex-switch/blob/v0.2.2/VALIDATION.md) · [查看本次变更](https://github.com/EwwwzhI/codex-switch/compare/v0.2.1...v0.2.2)
