# Codex 换源 v0.2.0

这次更新将图形程序更名为 **Codex 换源**。可以按项目选择会话，也可以从筛选结果中批量切换。确认前，清单会显示每条会话的原服务商、目标服务商和保留的模型。

![Codex 换源主窗口](https://raw.githubusercontent.com/EwwwzhI/codex-provider-switcher/v0.2.0/docs/images/gui-overview.png)

## 主要变化

- “项目”和“聊天”分开浏览。长标题可悬停预览，缺失文件的记录可隐藏。
- 支持项目全选、筛选结果全选和跨分区勾选。确认时请核对被筛选隐藏的会话。
- 通过“退出 Codex…”查看桌面端、CLI 和扩展后端，核对后再决定是否关闭。
- 默认关闭到系统托盘。再次打开桌面快捷方式会唤回原窗口。按 `Ctrl+Q` 完全退出工具。
- 支持带有 `items_revision_byte_offset` 字段的分页历史数据库，并保留旧结构兼容性。

## 下载与升级

下载 [Windows x64 压缩包](https://github.com/EwwwzhI/codex-provider-switcher/releases/download/v0.2.0/codex-provider-switcher-v0.2.0-windows-x64.zip)，按附件 `SHA256SUMS.txt` 核对校验值。程序未签名，Windows 可能提示“未知发布者”。

1. 退出旧版，包括可能仍在托盘中运行的实例。将压缩包完整解压到固定目录。
2. 运行 `Codex 换源.exe`。如原快捷方式指向 `CodexProviderSwitcher.exe`，可在新目录中运行 `.\install-shortcut.ps1` 重新创建。命令行入口仍为 `codex-provider.exe`。
3. 阅读[图文指南](https://github.com/EwwwzhI/codex-provider-switcher/blob/v0.2.0/docs/guide.md)，或打开压缩包内的 `使用说明.md` 和 `docs/guide.md` 查看操作截图、快捷键和恢复步骤。

## 写入前请确认

仅支持 Windows 本地会话。先保存工作并完全退出 Codex、CLI 和编辑器扩展后端。切换前会自动备份，若之后新增了消息，恢复会拒绝覆盖。初次使用请先验证一条测试会话。

工具保留原模型、聊天正文、项目归属和全局配置。请自行确认目标服务商的模型支持、认证和实际请求通道。本项目由社区独立维护，与 OpenAI 无隶属关系。
