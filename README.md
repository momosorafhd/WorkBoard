# WorkBoard · 工作板

一张放在 Windows 桌面上的便签式任务清单。自己点选、编辑会直接保存，让 Agent 整理时，先看提案，再决定哪些改动生效。

<img src="docs/preview.png" width="430" alt="工作板示例，包含准备分享、采购食材和长期散步任务">

| 使用方式 | 所需组件 | 确认提案 |
| --- | --- | --- |
| Windows 桌面 | Python、.NET、WebView2 | 工作板顶部「AI 待确认」 |
| Linux 命令行 | Python 标准库 | 本人运行 `review.py` |
| 双端同步（可选） | Windows 桌面、Linux、OpenSSH | 桌面提交，Linux 处理回执 |
| [小希核心管理台适配（可选）](integrations/xiaoxicore/README.md) | XiaoxiCore 插件宿主 | 登录后的工作板页面 |

前两种用法可以各自独立运行。默认不连接服务器，不要求小希账号或 AI 模型。

## 从示例开始

[示例文件](examples/tasks.json) 包含「准备周五分享」「采购下周食材」「午后散步 20 分钟」三项任务和四个子项。首次启动是空白清单，只有主动提交并批准后才会加入这些任务。截图还演示了手动设置进度、勾选子项和开启长期日程后的效果。

### Windows x64

安装 Python 3.12、.NET 9 SDK 和 Microsoft Edge WebView2 Runtime。请确认 `python.exe` 和 `dotnet` 在 PATH 中。在仓库根目录打开 PowerShell。

```powershell
python build.py --publish
Start-Process .\dist\WorkBoard.exe
```

窗口显示「本机模式」后运行下列命令。

```powershell
python agent.py propose --file examples/tasks.json --request demo-1
python agent.py queue
```

点「AI 待确认」，勾选需要的操作并提交。**本次提交范围内未勾选的操作将被拒绝**。只想暂缓处理时直接返回。批准后运行 `python agent.py list`。

移动程序时保留整个 `dist` 文件夹。可通过环境变量 `WORKBOARD_PYTHON` 指定 Python 解释器的绝对路径。程序在 `%LOCALAPPDATA%\WorkBoardCommunity` 保存本地数据。详见[桌面操作](docs/desktop.md)。

### Linux

使用带 sqlite3 的 Python 3.12。以下命令在临时目录中演示，适合第一次试用。

```bash
export WORKBOARD_HOME="$(mktemp -d)"
python3 agent.py propose --file examples/tasks.json --request demo-1
python3 agent.py queue
python3 review.py
python3 agent.py list
```

本人可在审核时输入 `all` 并核对数量，再输入 `YES` 批准。结束试用后执行 `unset WORKBOARD_HOME`，后续命令将使用 `$XDG_DATA_HOME/workboard`，未设置时默认 `~/.local/share/workboard`。无需启动常驻服务。Linux 独立模式不会自动重置长期日程。

## 桌面功能

- 五个主状态，支持半星优先级和日期筛选。收起子待办后，备注仍完整显示，点击即可修改。「自定义」节点归入进行中，可为左侧图标配色并添加进度前缀。
- 子待办可长按排序、单独勾选、删除和撤销。长期日程由 Windows 端跨天重置为进行中，完成后当天留在「正在进行」组并显示灰色标题。
- 本机保存文本和图片剪贴板，可关联文件夹。同步不包含剪贴板、关联路径和本机展开状态。

## 接入与开发

- [Windows 和 Linux Agent 接口](docs/agent.md)
- [可选 SSH 同步、数据流与备份](docs/sync.md)
- [小希核心管理台插件（可选）](integrations/xiaoxicore/README.md)

`engine.py` 负责校验、SQLite 事务、提案审批和同步合并。`desktop.py` 连接 Windows 界面和 Agent 命名管道。`server.py` 只在同步期间通过 SSH 标准输入输出交换一次数据。`Board/template.html` 与 `Board/review.*` 是界面源文件，修改后重新执行构建。

```bash
python build.py --plugin
python tests/test_board.py
python tests/test_local.py
python tests/test_exchange.py
```

Windows 还可执行 `python tests/test_pipe.py`。安装 Edge 和 Python 包 `playwright` 后，运行 `python tests/test_sort.py`、`python tests/test_ui.py` 验证交互。`python tests/preview.py` 只使用示例数据生成预览图。

## 许可证

[MIT + NO CLAUDE License（MITNC-1.0）](LICENSE)，上游模板为 [the-shop/mitnc](https://github.com/the-shop/mitnc)。标识符为 `LicenseRef-MITNC-1.0`。依赖组件见[第三方说明](THIRD_PARTY.md)。
