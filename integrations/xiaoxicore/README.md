# 小希核心管理台适配（可选）

仅在使用 [XiaoxiCore](https://github.com/momosorafhd/XiaoxiCore) 且需要浏览器管理台时启用。独立桌面、两个 Agent 接口、SSH 同步均可脱离本插件使用。

在 WorkBoard 仓库根目录执行 `python build.py --plugin`。将生成的 `build/plugins/workboard` 目录整体复制到宿主插件目录，按宿主的模块配置启用 `workboard`。请先备份已有同名插件，勿覆盖运行数据。可用配置示例：

```json
{"enabled":true,"config":{"backup_minutes":30}}
```

如果希望手机竖屏下也能快速打开，可在宿主管理台的总览和侧栏各添加一个「工作板」链接。插件不会改写宿主导航。登录管理台后直接访问同源路径 `/api/modules/workboard/board.html`。网页使用宿主的会话和 CSRF 校验，不需要单独的 Web 服务。任务、备注、子待办和进度使用普通文本输入，页面会请求浏览器关闭自动填充。备份间隔是检查周期，同一自然日只保留一个自动备份。

- 宿主需提供插件 API v1 的 `context.data_dir`、`context.services.provide` 和 `context.http.register`，并支持 `/api/auth/session` 与模块路由。
- 插件注册 `workboard` 服务。宿主侧可调用 `service.tool({"cmd":"list"}, kind)`。若桥接层未注册工具，需要在宿主中单独接线并限制调用权限。安装插件不会自动向所有模型授权，也不会自动添加导航菜单。
- 若要与 Windows 同步，按[同步说明](../../docs/sync.md)将 data_dir 和 Linux CLI 的 WORKBOARD_HOME 指向插件实际数据目录。server 指向生成目录中的 server.py。不要把数据放到公开静态目录。

测试覆盖插件的资源读取、提案审批、编辑、刷新和移动端布局。宿主的登录、菜单和工具路由取决于部署版本。
