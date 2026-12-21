# Windows 与 Linux 同步（可选）

适用于一台 Windows 桌面和一个 Linux 数据目录。开始前备份两端，首次建议使用空的 Linux 目录。两端按系统本地日期处理时间，请使用相同时区。

1. 在 Linux 放置 `server.py`、`engine.py`。若还需要本地命令，放入 `agent.py`、`review.py`。只需 Python 3.12 标准库。准备一个仅部署账户可访问的专用数据目录。
2. 在 Windows OpenSSH 中配置已验证主机的别名，确保该账号能够非交互登录、执行 python3、读写该数据目录。不要把私钥或密码写入仓库。
3. 退出托盘中的工作板，把 [sync.example.json](../examples/sync.example.json) 复制为 `%LOCALAPPDATA%\WorkBoardCommunity\sync.json`。host 改为 SSH 别名，server 和 data_dir 分别改为 Linux 脚本和数据目录的绝对路径。Linux CLI 的 `WORKBOARD_HOME` 也应指向该目录。
4. 重启工作板。点击「AI 待确认 → 立即同步」并核对同步时间。在 Linux 执行 `python3 agent.py list` 检查结果。

## 数据流

Windows 每约一分钟或编辑后通过 SSH 执行一次 `python3 server.py --data-dir ...`，使用标准输入输出传递任务、提案、审批和冲突。Linux 端不监听额外端口。请勿向 Agent 公开该内部同步接口。文件夹路径、剪贴板、本机配色和子项排序不参与同步。

双方按任务编号与上次共同版本比较。独立字段可以自动合并，同一字段的冲突交给用户在桌面确认。请求编号用于重试时复用回执。离线时可以编辑，远端批准结果以同步回执为准。Linux 端不主动重置长期日程。

## 备份和停用

关闭桌面，暂停远端写入，使用 SQLite 备份或一致的离线副本保存两端 workboard.db。Windows 另备份工作板.json、ClipImages 和自己的同步配置。单端恢复可能造成同步序号或基准不一致，勿通过修改序号强行覆盖。停用前先确认没有未完成的同步和审批，退出后移出 sync.json，重启即恢复本机模式。
