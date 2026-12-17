<p align="center">
  <img src="provider_switcher/assets/app-icon.png" width="92" alt="Codex 换源图标">
</p>

<h1 align="center">Codex 换源</h1>

<p align="center">在 Windows 上为已有的 Codex 会话切换服务商，保留原模型、聊天记录和项目归属。</p>

<p align="center">
  <a href="https://github.com/EwwwzhI/codex-provider-switcher/releases/download/v0.2.0/codex-provider-switcher-v0.2.0-windows-x64.zip">下载 Windows x64 版 · v0.2.0</a> ·
  <a href="docs/guide.md">图文指南与命令行</a> ·
  <a href="CHANGELOG.md">更新记录</a> ·
  <a href="VALIDATION.md">验收报告</a>
</p>

<p align="center">
  <a href="https://github.com/EwwwzhI/codex-provider-switcher/actions/workflows/tests.yml"><img alt="Windows 测试" src="https://github.com/EwwwzhI/codex-provider-switcher/actions/workflows/tests.yml/badge.svg"></a>
  <a href="https://github.com/EwwwzhI/codex-provider-switcher/releases/latest"><img alt="已发布版本" src="https://img.shields.io/github/v/release/EwwwzhI/codex-provider-switcher"></a>
  <a href="LICENSE"><img alt="MIT 许可证" src="https://img.shields.io/badge/license-MIT-087558"></a>
</p>

更换默认服务商后，旧会话可能仍指向原来的服务商。你可以只换一条会话，也可以按项目或筛选结果批量切换。工具先列出变更，确认后自动备份，再更新本地会话。全局默认配置保持不变。

![Codex 换源主窗口。左侧按项目和聊天浏览会话，右侧选择目标服务商并查看详情](docs/images/gui-overview.png)

图中“桌面工具箱”有 3 条会话，其中 1 条文件缺失，勾选项目会选中其余 2 条。如果选择 Studio API，已经使用它的会话会保持不变，只有 1 条需要修改。[查看这次切换的预览](docs/images/switch-preview.png)

## 安装与升级

1. 在 [Releases](https://github.com/EwwwzhI/codex-provider-switcher/releases) 下载文件名以 `windows-x64.zip` 结尾的压缩包。可用 `Get-FileHash` 计算 SHA-256，与同一发布页的 `SHA256SUMS.txt` 核对。
2. 将整个压缩包解压到固定目录，双击 **Codex 换源.exe**。使用发布包无需安装 Python。未签名程序可能触发 Windows SmartScreen 提示，请先核实来源。
3. 如需桌面快捷方式，在解压目录打开 PowerShell，运行 `.\install-shortcut.ps1`。

从 `v0.1.0` 升级到 `v0.2.0` 时，请先关闭旧版 `CodexProviderSwitcher.exe`，再解压新版并重新创建快捷方式。以后升级前，如程序已收起到托盘，请右键托盘图标选择“退出 Codex 换源”。

## 第一次切换

> [!WARNING]
> 切换和恢复会写入本地数据。请先保存工作，等待任务结束，并完全退出 Codex 桌面端、CLI 和编辑器扩展后端。初次使用建议先选一条可丢弃的测试会话。

1. **找到会话。** 左下角“数据目录”可查看或切换目录。按 `Ctrl+F` 搜索，或在“项目”“聊天”中浏览。单条直接点标题，批量操作勾选行首或项目名旁的复选框。
2. **检查运行状态。** 如右下角仍显示“Codex 运行中”，可以点“退出 Codex…”核对进程，也可以手动关闭后按 `F5` 刷新。
3. **预览并确认。** 点右侧目标服务商，核对会话、目标和保留的模型。特别留意被筛选隐藏的勾选。点“确认切换”才会写入，取消预览不会修改会话。
4. **验证结果。** 重新打开 Codex 检查历史记录。工具只验证本地变更，实际请求通道需在目标服务端核对。如需撤销，先阅读[恢复条件](docs/guide.md#restore)，新增消息会阻止覆盖。

## 常用操作

| 想做什么 | 操作 |
| --- | --- |
| 只切换当前筛选结果 | 先清空原有勾选，再点搜索框旁的“全选”或在列表中按 `Ctrl+A` |
| 查看完整标题 | 鼠标悬停约 0.4 秒，或选中会话后按 `F2` |
| 不显示灰色记录 | 打开“隐藏缺失”，不会删除会话 |
| 暂时收起窗口 | 默认点 × 或按 `Alt+F4` 收起到系统托盘，单击托盘图标或再次打开快捷方式即可唤回 |
| 完全退出换源工具 | 在主窗口按 `Ctrl+Q`，或右键托盘图标选择“退出 Codex 换源” |
| 请求退出 Codex 及相关后端 | 点“退出 Codex…”或按 `Ctrl+Shift+Q`，核对进程后再决定是否继续 |

更多操作见[图文指南](docs/guide.md)，包括[批量选择](docs/guide.md#selection)、[托盘设置](docs/guide.md#tray)、[备份与恢复](docs/guide.md#restore)和[命令行示例](docs/guide.md#cli)。

## 从源码运行

在 Windows 上使用独立的 CPython 环境。以下命令在仓库根目录的 PowerShell 中执行。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gui_main.py
```

<details>
<summary>合成数据、测试、打包与项目结构</summary>

若只想试用界面，可先完全退出已有窗口和托盘实例，再运行下列命令。演示目录应为空，运行后会生成 4 条虚构会话。

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python tools\create_demo.py .\artifacts\demo
& $python gui_main.py --codex-home .\artifacts\demo
& $python cli_main.py --codex-home .\artifacts\demo list --include-agents --include-archived
```

在 PowerShell 7 中运行测试或构建。构建脚本会先跑完整测试，再打包 GUI 和 CLI，最后使用合成数据验证两个可执行文件。输出目录为 `dist\`。

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\build.ps1 -Python .\.venv\Scripts\python.exe
```

| 位置 | 职责 |
| --- | --- |
| `provider_switcher/core.py` | 读取目录、校验文件和历史索引、切换、备份与恢复 |
| `provider_switcher/gui.py`、`sidebar.py`、`widgets.py` | 窗口、托盘、分组、勾选和预览 |
| `provider_switcher/instance.py` | Windows 单实例和窗口唤回 |
| `provider_switcher/processes.py`、`exit_dialog.py` | 进程身份核对和分步退出确认 |
| `provider_switcher/cli.py` | 命令行参数和 JSON 输出 |
| `tests/`、`tools/` | 回归测试、演示数据、图标、打包配置和许可证收集 |

</details>

## 隐私与反馈

Codex 换源是独立社区工具，与 OpenAI 无隶属关系。它直接处理 Windows 本地会话文件和 SQLite 数据库。Codex 的存储结构可能变化，遇到未知历史偏移字段时工具会阻止切换。

反馈问题请使用合成数据，附复现步骤和预期结果。**请勿上传真实聊天、数据库、备份、认证信息或未脱敏截图。** 安全问题请按[安全政策](SECURITY.md)私下报告。

项目源码采用 [MIT 许可证](LICENSE)。第三方组件的许可说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
