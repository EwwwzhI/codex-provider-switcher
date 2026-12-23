# Codex Switch v0.2.1

**Codex 换源已更名为 Codex Switch。** 在主窗口左下角就能调整启动和关闭方式，即使关闭了托盘常驻，也能随时重新开启。

[下载 Windows x64 版](https://github.com/EwwwzhI/codex-provider-switcher/releases/download/v0.2.1/codex-provider-switcher-v0.2.1-windows-x64.zip) · [SHA-256 校验文件](https://github.com/EwwwzhI/codex-provider-switcher/releases/download/v0.2.1/SHA256SUMS.txt) · [图文指南](https://github.com/EwwwzhI/codex-provider-switcher/blob/v0.2.1/docs/guide.md)

## 新版设置

- **托盘与窗口同步。** 在左下角或托盘右键菜单打开设置，“关闭时收起到托盘”会在两处同步更新。“隐藏文件缺失的会话”也会同步到会话列表。
- **启动方式可选。** “开机自动启动”和“启动时收起到托盘”默认关闭。两项都开启后，登录 Windows 时工具会在托盘中运行，第一次打开主窗口时才加载会话。
- **统一图标。** 主窗口、设置页、托盘和快捷方式都使用蓝色折叠双箭头，包含从 16 到 256 像素的 13 个尺寸。

<img src="https://raw.githubusercontent.com/EwwwzhI/codex-provider-switcher/v0.2.1/docs/images/preferences.png" width="388" alt="Codex Switch v0.2.1 设置面板"> <img src="https://raw.githubusercontent.com/EwwwzhI/codex-provider-switcher/v0.2.1/docs/images/tray-menu.png" width="244" alt="托盘右键菜单">

## 从 v0.2.0 升级

1. 在旧版主窗口按 `Ctrl+Q` 完全退出。默认点 × 会收起到托盘。
2. 下载 Windows x64 压缩包，核对 SHA-256 后完整解压到固定目录。双击 **Codex Switch.exe** 即可运行，无需安装 Python。程序未签名，Windows 可能提示“未知发布者”。
3. 旧快捷方式指向 `Codex 换源.exe`。在新目录打开 PowerShell，运行 `.\install-shortcut.ps1` 创建新快捷方式。原有关闭偏好和“隐藏缺失”设置会保留，命令行仍使用 `codex-provider.exe`。

![Codex Switch 主窗口，左下角新增设置入口](https://raw.githubusercontent.com/EwwwzhI/codex-provider-switcher/v0.2.1/docs/images/gui-overview.png)

切换或恢复前，请先保存工作并退出 Codex、CLI 和编辑器扩展后端。工具会在切换前自动备份。若会话已有新消息，恢复时会拒绝覆盖。首次使用建议先验证一条测试会话。

[查看验收报告](https://github.com/EwwwzhI/codex-provider-switcher/blob/v0.2.1/VALIDATION.md) · [查看本次变更](https://github.com/EwwwzhI/codex-provider-switcher/compare/v0.2.0...v0.2.1)
