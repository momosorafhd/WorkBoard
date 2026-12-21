# 第三方组件

WorkBoard 的项目代码使用根目录 LICENSE。下列组件保留各自的许可。

- Windows 客户端引用 [Microsoft.Web.WebView2 1.0.2903.40](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.2903.40)，构建时由 NuGet 获取。再分发构建产物前请检查该包内的 LICENSE.txt 和 NOTICE.txt。
- Python、.NET 桌面运行时和 WebView2 Runtime 由使用者安装。启用双端同步才需要 OpenSSH。
- 可选的浏览器回归测试使用 [Playwright for Python](https://github.com/microsoft/playwright-python)，不属于运行依赖。
- 可选管理台适配器使用 [XiaoxiCore](https://github.com/momosorafhd/XiaoxiCore) 的插件接口。仓库不包含该宿主的运行数据或配置。
