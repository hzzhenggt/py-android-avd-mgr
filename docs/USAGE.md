# 使用说明

## 环境部署

点击“环境 / 部署”配置本地路径、Google 下载代理并使用手动或自动部署。SDK 缺失时管理器会自动打开此窗口。操作流程见 [快速部署](QUICKSTART.md)。

## 列表与选择

启动管理器后，使用搜索框匹配实例名、Android 版本或 API。Ctrl/Shift 可多选，操作会按队列逐个执行。新创建的 AVD 在下次刷新后出现。

- **已停止**：当前未识别到该 AVD 的在线连接，不等同于已经扫描并排除了所有外部进程。
- **启动中**：管理器已创建启动进程，等待 ADB 识别；超过 240 秒会提示检查日志。
- **运行中**：ADB 状态为 device，且控制台返回的 AVD 名称与列表实例一致。系统桌面或应用仍可能在初始化。
- **离线 / 待确认**：配置的固定端口上有连接，但无法核对身份。管理器不会将它作为可操作目标。

实验环境开关仅控制列表可见性；不会为 ARM 镜像补齐运行能力。

## 启动、停止与窗口

点击“启动”创建模拟器进程。默认加载 Quick Boot 快照；首次启动或快照失效时需要冷启动。将全局 `quickboot` 或 AVD 的 `manager.quickboot` 设为 false，可禁用快照加载与保存。

“停止”通过目标设备的 `emu kill` 请求退出，不强杀同名进程，不执行清空数据。按钮完成表示关闭请求已返回，快照保存和进程退出仍可能需要时间。

“打开画面”查找并尝试前置对应的 Android Emulator 窗口。Windows 前台窗口策略可能阻止抢占焦点，此时可从任务栏切换。无窗口实例没有可定位的原生窗口。

双击已连接实例尝试打开画面，双击未连接实例请求启动。退出管理器不关闭已经启动的模拟器。

## APK、Root 和截图

“安装 APK”选择单个 `.apk` 文件，对每个选中设备执行 `adb -s SERIAL install -r FILE`。它不会自动处理 `.apks`、XAPK、split APK 集合、签名不一致或 ABI 不匹配。

“ADB Root”执行 `adb root`。是否允许取决于系统镜像；生产版/Google Play 镜像可能拒绝。成功获得 ADB 调试 shell root 不表示安装了 Magisk、su 或给应用授予 root。

“截图”使用设备 `screencap`，保存到 `data/screenshots`，文件名包含实例名和时间。截图包含设备当前画面，分享前确认内容。

## 日志与目录

- `data/logs/manager.log`：管理器操作及错误。
- `data/logs/manager-实例名.log`：模拟器启动输出，追加保存。
- `data/screenshots/`：截图。
- “设备目录”：打开所选实例的配置和数据目录；未选择时打开 AVD 根目录。

这里的 `data` 指配置的 `data_dir`，可以改为其他目录。日志可能包含本机路径、包名和 SDK 错误内容；这些运行文件默认不会进入 Git。

## 命令行入口

```powershell
python emulator_manager.py          # 打开管理器
python emulator_manager.py --setup  # 打开管理器并进入环境部署
python emulator_manager.py --check  # 输出路径、SDK 检查与发现的 AVD
python emulator_manager.py --smoke  # 打开窗口后约 1.8 秒退出，用于界面冒烟检查
python tools/create_basic13.py --help
python -m unittest discover -s tests -v
python tools/setup_environment.py --help
```

`--smoke` 不启动、停止或安装任何模拟器应用，但会执行只读设备查询；ADB 可能自动启动本地 ADB server。
