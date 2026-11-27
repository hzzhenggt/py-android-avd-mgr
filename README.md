# py-android-avd-mgr

一个简单的 Windows Android AVD 桌面管理器，使用 Python 标准库和 Tkinter 编写。为已经安装的 Android Emulator 提供设备列表、启动/停止、窗口定位、APK 安装、ADB Root 和截图入口。

它调用本机 Android SDK 工具，并支持 GUI 或命令行自动准备缺失的基础环境。源码不包含 Android Emulator、系统镜像、APK 或用户设备数据。当前版本为 **0.2.0**，界面为简体中文。

## 项目初衷与目标

### 目标
**初衷我是游戏测试开发，有很多兼容性和系统想，同时也想让LLM操作手机，还想做一些老旧android的apk 反编译和维护工作，我自己本身并没有学过android开发，所以主要是用llm**


### 方案
- 使用谷歌开源android模拟器开构建特定android api的模拟器
- 要能支持root
- 要有gui
- 能深度模拟某个系统 比如三星s23u Android 13 / One UI 5.1

## 功能

- 从 AVD 目录和 `.ini` 指针发现实例，展示 Android 版本、架构、配置和连接状态。
- 搜索、Ctrl/Shift 多选、批量启动/停止/安装 APK，后台执行命令。
- 默认 Quick Boot，可按实例关闭；自动选择空闲的控制台/ADB 端口对，也可配置固定端口。
- 停止、安装、Root、截图和打开窗口前再次核对实际 AVD 名称。
- 每 4 秒刷新状态，保留操作及启动日志。关闭管理器后模拟器继续运行。
- 环境 GUI：路径配置、环境/虚拟化检查、Google 连接测试、手动命令和自动安装。
- 下载代理：system/direct/custom 模式，自定义 HTTP/CONNECT 代理覆盖元数据、工具和镜像下载。

## 运行条件

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows 10/11 x64，交互式桌面；当前仅验证 Windows 11 x64 |
| Python | Python 3.10+，包含 Tcl/Tk；本地验证 CPython 3.12.3 |
| SDK | 使用时需要 Platform-Tools、Emulator 和 AVD/镜像，可通过环境 GUI 自动部署 |
| 虚拟化 | BIOS/UEFI 启用虚拟化，Windows Hypervisor Platform 可用 |
| 建议资源 | 单实例主机 8 GB 内存起，建议 16 GB；准备至少 10 GB 可用磁盘，镜像和快照另计 |
| Python 包 | 无第三方运行依赖，无需 `pip install` |

Windows ARM、Linux/macOS、WSL ARM 镜像和手机厂商原厂固件不在当前支持范围。x86/x86_64 AVD 的测试结果不代表 ARM-only 应用或三星等厂商系统的兼容性。

## 快速运行

**首次使用先看 [基础环境快速部署](docs/QUICKSTART.md)。** 自动部署只需 Python，无需提前安装 Android Studio 或 Java。点击主界面的“环境 / 部署”开始；SDK 缺失时自动进入部署窗口。

在项目目录执行：

```powershell
python --version
python -m tkinter
python emulator_manager.py --check
python emulator_manager.py
python emulator_manager.py --setup  # 直接打开环境部署窗口
```

`python -m tkinter` 会弹出测试窗口，确认后关闭即可。也可双击 `start-manager.bat`。如果电脑上有多个 Python，优先使用下面的虚拟环境方法，避免调用到旧版本。

SDK 默认从 `ANDROID_HOME`、兼容变量 `ANDROID_SDK_ROOT`、PATH 中的 `adb.exe` 或 `%LOCALAPPDATA%\Android\Sdk` 查找。默认 AVD 目录为 `ANDROID_AVD_HOME`，未设置时使用 `%USERPROFILE%\.android\avd`。

如需显式配置：

```powershell
Copy-Item config.example.json config.local.json
notepad config.local.json
```

`config.local.json` 已加入忽略列表，填写自己的 SDK 和 AVD 路径即可。详细配置、从零部署及验收步骤见 [部署文档](docs/DEPLOYMENT.md)。

## 创建 Android 13 Basic

先通过 Android Studio SDK Manager 或 `sdkmanager` 安装官方 `system-images;android-33;default;x86_64` 并接受对应条款，然后执行：

```powershell
python tools/create_basic13.py
```

脚本创建独立的 `Basic_API33`：4 核、2 GB 内存、720×1600、4 GB 数据分区、Quick Boot。它复用已安装镜像，不下载镜像、不自动接受许可、不覆盖同名实例。也可用 `--image-dir` 指向已安装的官方镜像目录。具体步骤见部署文档。

## 文档

- [快速部署：GUI 自动、手动和 CLI 自动化](docs/QUICKSTART.md)
- [部署、配置、升级与迁移](docs/DEPLOYMENT.md)
- [日常操作和命令说明](docs/USAGE.md)
- [故障排查](docs/TROUBLESHOOTING.md)
- [验证范围与已知限制](docs/VALIDATION.md)
- [贡献指南](CONTRIBUTING.md)
- [变更记录](CHANGELOG.md)

## 许可

本项目代码使用 [AGPL-3.0 License](LICENSE)。Android SDK、Emulator、系统镜像和应用各自受对应许可证/使用条款约束，本项目的 AGPL-3.0 许可不涵盖这些外部组件。源码包不附带任何镜像、SDK、厂商固件或设备快照。
