# Windows 部署与配置

本项目是本地桌面程序，直接在需要运行模拟器的 Windows 用户会话中启动。无需 Web 服务、数据库、端口映射或 Docker 部署。

**推荐入口：[基础环境快速部署](QUICKSTART.md)**。0.2.0 起提供“环境 / 部署”GUI 和 `tools/setup_environment.py`，支持自动安装缺失的官方基础组件和下载代理，这条路线无需 Java。以下 SDK Manager 步骤保留为手动部署路线。

## 1. 安装 Python

安装 Python 3.10 或更新版本，保留安装器中的 Tcl/Tk 组件。打开 PowerShell 验证：

```powershell
py -3 --version
py -3 -m tkinter
```

安装信息：[Python Windows 文档](https://docs.python.org/3/using/windows.html)。项目没有第三方 Python 运行依赖。

## 2. 安装 SDK 与虚拟化支持

可以安装 [Android Studio](https://developer.android.com/studio)，在 SDK Manager 中安装 Android SDK Platform-Tools、Android Emulator、Android SDK Command-line Tools，以及所需系统镜像。记下界面显示的 Android SDK Location。

如使用命令行安装，先按官方说明安装 Command-line Tools 和匹配的 JDK。以下示例使用默认 SDK 位置；请按实际安装目录修改：

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$sdkmanager = Join-Path $env:ANDROID_HOME 'cmdline-tools\latest\bin\sdkmanager.bat'
& $sdkmanager --licenses
& $sdkmanager 'platform-tools' 'emulator' 'system-images;android-33;default;x86_64'
```

按提示阅读并接受需要的许可。本项目不代替用户接受 SDK 条款。Android Studio 自带 JDK；纯命令行环境需要为 SDK 工具配置可用的 `JAVA_HOME`。

在 BIOS/UEFI 启用 CPU 虚拟化，在 Windows 功能中启用 **Windows Hypervisor Platform**；按系统要求重启，然后检查：

```powershell
& "$env:ANDROID_HOME\emulator\emulator.exe" -accel-check
& "$env:ANDROID_HOME\platform-tools\adb.exe" version
```

官方依据：[sdkmanager](https://developer.android.com/tools/sdkmanager)、[硬件加速](https://developer.android.com/studio/run/emulator-acceleration)。

## 3. 获取项目并创建运行环境

将源码解压或克隆到可写目录，进入包含 `emulator_manager.py` 的项目根目录。推荐创建虚拟环境以固定 Python 版本：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m tkinter
.\.venv\Scripts\python.exe emulator_manager.py --check
```

不需要激活环境，也不需要安装 requirements。`start-manager.bat` 会优先使用环境变量 `PY_ANDROID_AVD_PYTHON` 指定的解释器，其次是项目 `.venv`，之后尝试 `py -3` 和 `python`。

## 4. 配置路径

```powershell
Copy-Item config.example.json config.local.json
notepad config.local.json
```

例如将 AVD 和运行输出都存放在项目目录：

```json
{
  "sdk_root": "%LOCALAPPDATA%/Android/Sdk",
  "avd_home": "avd",
  "data_dir": "data",
  "quickboot": true,
  "ports": {"Basic_API33": 5564},
  "experimental_avds": []
}
```

JSON 中 Windows 路径可使用 `/`，或把反斜杠写为 `\\`。配置文件中的相对路径相对于该文件目录解析，支持环境变量和 `~`。

| 配置 | 行为 |
| --- | --- |
| sdk_root | 非空时优先；否则 ANDROID_HOME → ANDROID_SDK_ROOT → PATH 的 adb.exe → Windows 默认 SDK 目录 |
| avd_home | 非空时优先；否则 ANDROID_AVD_HOME → 用户 `.android/avd` |
| data_dir | 操作日志、启动日志和截图；默认项目 `data` |
| quickboot | 新发现设备的默认启动方式，true 使用 Quick Boot，false 使用 `-no-snapshot` |
| ports | 可选固定控制台端口，5554–5680 的偶数且不可重复；相邻奇数端口留给 ADB |
| experimental_avds | 默认隐藏的实例名称，通过“显示实验环境”查看；ARM 配置会自动归入实验列表 |
| download_proxy | mode 为 system/direct/custom；custom 的 url 例如 http://127.0.0.1:7890。仅影响资源下载，详见快速部署文档 |

AVD 的 `config.ini` 可通过 `manager.quickboot=true/false` 覆盖全局启动方式。手动编辑配置文件后重启管理器；GUI“保存并应用配置”立即生效。AVD 文件列表在刷新时重新发现。

不配置固定端口时，管理器检查 ADB 已占用端口、本进程尚在启动的实例，以及本机控制台/ADB 端口对，自动选择可用端口。这不能消除两个独立管理器同时启动时的竞争；建议同一 AVD 目录只开一个管理器。

## 5. 创建或复用 AVD

已有 Android Studio AVD 时，将 `avd_home` 指向对应目录即可。支持标准 `.ini` 中的 `path`、`path.rel` 指针，也支持目录内直接存放的 `*.avd/config.ini`。不会迁移或清除已有设备数据。

新建轻量 Android 13 实例：

```powershell
.\.venv\Scripts\python.exe tools/create_basic13.py
```

镜像装在其他目录时：

```powershell
.\.venv\Scripts\python.exe tools/create_basic13.py --image-dir 'D:/AndroidImages/android-33/x86_64'
```

可用 `--name MyBasic13` 创建不同名称。脚本检查 API、架构、tag 和必需镜像文件，遇到同名配置或目录会拒绝覆盖。新实例遵循官方镜像的初始语言和时区，不自动安装额外应用。

其他 Android 版本建议通过 Android Studio Device Manager 创建，再交由本工具管理。

## 6. 启动与验收

```powershell
.\.venv\Scripts\python.exe emulator_manager.py --check
.\.venv\Scripts\python.exe emulator_manager.py
```

或双击 `start-manager.bat`。第一次启动系统需要初始化；Quick Boot 在保存快照后生效。

验收：列表能发现目标 AVD → 启动后显示 ADB 已连接 → 在模拟器中确认桌面 → 尝试截图并检查 `data/screenshots` → 点击停止并确认对应窗口退出。日志位于 `data/logs`。列表“运行中”只代表 ADB 在线，不表示应用或系统启动全部完成。

`--check` 输出本机诊断 JSON；SDK 工具缺失时返回退出码 1。输出含本地路径，公开反馈前自行脱敏。

## 7. 升级、迁移与移除

更新源码前先关闭管理器。保留 `config.local.json` 和运行数据；不要用源码包覆盖用户 AVD。停止模拟器后再备份完整 AVD 目录和 `.ini` 指针。

AVD 配置和指针可能含系统镜像及用户数据的绝对路径，迁移到另一台电脑后需要调整。SDK、系统镜像和模拟器版本变化可能让旧快照失效，应准备重新冷启动。详见 [官方快照文档](https://developer.android.com/studio/run/emulator-snapshots)。

本工具不注册服务、不修改系统 PATH、不添加防火墙规则。移除源码即可移除管理器；SDK、AVD、截图和日志由使用者自行保留或处理。
