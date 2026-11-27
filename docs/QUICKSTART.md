# 基础环境快速部署

目标：安装并运行独立的 Android 13 AOSP 基础模拟器。先准备 **Windows x64 + Python 3.10 或更新版本（含 Tkinter）**。无需第三方 Python 包。

## GUI 自动部署

1. 解压源码，双击 `start-manager.bat`，或运行 `python emulator_manager.py --setup`。
2. 打开主界面的“环境 / 部署”。SDK 缺失时会自动进入该窗口。
3. 设置 SDK、AVD、下载/日志目录。新部署建议使用可写的空 SDK 目录，例如 `D:/Android/sdk`；完整的已有组件可以复用。
4. 设置代理：`system` 使用 Python 检测到的环境变量/Windows 系统代理；`direct` 忽略代理并直连；`custom` 填写 HTTP 代理，例如 `http://127.0.0.1:7890`，需要支持 HTTPS CONNECT。
5. 在“环境检查”点击“测试 Google 元数据连接”。
6. 回到“自动部署”，保留“同时创建 AVD”，按需修改实例名，点击“读取计划并自动部署”。
7. 阅读本次官方组件条款和下载计划，点击“接受条款并安装”，观察阶段、进度和日志。
8. 完成后关闭部署窗口，在管理器选择新实例并启动。第一次初始化需要冷启动；正常退出保存快照后可使用 Quick Boot。

自动安装 Google 官方 Windows x64 Platform-Tools、稳定版 Emulator，以及 API 33 default/AOSP x86_64 镜像。Python 读取官方元数据、下载 ZIP、核对大小和官方校验和后解压；此路线**不要求 Android Studio、Java 或 sdkmanager**。

基础实例为 4 核、2 GB、720×1600、4 GB 配置数据分区。实际磁盘文件大小会受 Emulator 初始化影响。新实例使用镜像默认语言和时区，不自动添加 Google Play、三星应用或其他 APK。

## 手动部署 / 接入已有环境

1. 使用 [Android Studio SDK Manager](https://developer.android.com/studio) 安装 Platform-Tools、Emulator 和系统镜像。Android 13 Basic 需要 `system-images;android-33;default;x86_64`。
2. 在“环境 / 部署”选择已有 SDK、AVD 目录，点击“保存并应用配置”。
3. 在“环境检查”运行检查，已有 AVD 刷新后可直接管理。
4. 如需基础实例，在“手动部署”页填写实例名，点击“创建 / 保留基础 AVD”。镜像不在标准目录时，可浏览指定已安装镜像目录。

命令行 SDK 用户可点击“生成 sdkmanager 命令”，命令将显示并复制到剪贴板，由用户在 PowerShell 中执行。这条路线需要另装 Command-line Tools 和匹配的 JDK；custom 代理转成官方 `--proxy` 参数。system/direct 模式不会修改 Java 的系统级代理设置。

## 命令行自动化

复制 `config.example.json` 为 `config.local.json`，按需填写：

```json
{
  "sdk_root": "D:/Android/sdk",
  "avd_home": "avd",
  "data_dir": "data",
  "download_proxy": {
    "mode": "custom",
    "url": "http://127.0.0.1:7890"
  }
}
```

在项目目录执行：

```powershell
python tools/setup_environment.py check
python tools/setup_environment.py plan
python tools/setup_environment.py licenses
# 阅读条款，接受后显式添加此参数；自动化系统也由操作方决定接受。
python tools/setup_environment.py install --accept-licenses
python emulator_manager.py
```

其他用法：

```powershell
# 单次代理覆盖，不改保存的配置
python tools/setup_environment.py plan --proxy http://127.0.0.1:7890
python tools/setup_environment.py plan --direct
# 另一份配置，仅装 SDK 和镜像，不创建 AVD
python tools/setup_environment.py install --config config.local.json --accept-licenses --no-avd
# 已有镜像时仅创建实例
python tools/setup_environment.py create --name MyBasic13
```

## 代理和部署边界

- 自定义代理支持不带用户名/密码的 `http://主机:端口`，可承载 Google HTTPS 下载；暂不支持 SOCKS 或代理认证，可使用代理软件的本地 HTTP 端口。
- custom 不因 `NO_PROXY` 绕过，覆盖元数据、SDK 和镜像下载；不修改 Windows 系统代理或模拟器应用的联网代理。
- 仅访问 Google 官方 HTTPS 仓库，不替换镜像源，不关闭 TLS 证书校验。
- 完整的已有组件跳过；发现不完整组件目录时停止，不覆盖修复。同名有效 AVD 保留，不完整同名目录交由用户处理。
- 取消后保留已完成组件。未完成组件在临时目录解压，验证后才发布到目标目录；重试复用已校验的完整缓存，`.part` 重新下载，暂不支持断点续传。
- Python、BIOS 虚拟化、Windows Hypervisor Platform 和系统重启由用户处理。部署完成表示文件和基础配置就绪，仍须检查加速并实际启动验收。
- 自动部署记录保存在运行目录；之后使用 Google SDK Manager 时仍可能需要完成它自己的许可流程。

GUI 部署日志在 `data/logs/deployment.log`，缓存位于 `data/downloads`，来源及许可摘要位于 `data/install-receipts`。其中 `data` 指配置的 data_dir。代理连接、证书、校验或磁盘错误会显示在日志中。

更多信息见 [部署文档](DEPLOYMENT.md) 和 [故障排查](TROUBLESHOOTING.md)。
