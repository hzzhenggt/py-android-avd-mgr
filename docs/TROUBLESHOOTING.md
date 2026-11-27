# 故障排查

## 自动部署 / Google 代理

先在“环境检查”测试 Google 元数据连接。custom 填写 HTTP/CONNECT 地址，例如 `http://127.0.0.1:7890`；SOCKS、带密码的 URL 和路径均不接受。direct 忽略系统代理，system 使用 Python 检测的代理设置。

连接拒绝通常表示代理未监听指定端口；证书失败需要检查系统信任或代理配置，部署器不关闭 TLS 验证。下载大小/校验和失败时不会发布该组件，重试会重新下载不完整文件。磁盘不足时确认 SDK 盘和缓存盘都可用。

“组件目录存在但不完整”时，选择新的空 SDK 目录或通过官方 SDK Manager 手动修复；自动部署器不覆盖原目录。取消网络读取最多需要等待当前请求超时，已安装的完整组件保留。详细路径见 [快速部署](QUICKSTART.md)。

## 双击后无窗口

在 PowerShell 切换到项目根目录，用 `python emulator_manager.py` 查看完整错误。确认使用 Python 3.10+，`python -m tkinter` 能打开测试窗口。多版本 Python 可用 `.venv` 或 `PY_ANDROID_AVD_PYTHON` 固定解释器；该变量填写可执行文件路径，不带命令行参数。

## 找不到 SDK / adb.exe / emulator.exe

执行 `python emulator_manager.py --check`，检查输出的 sdk 路径。安装 Platform-Tools 和 Emulator，并在 `config.local.json` 指定实际 SDK 根目录。`sdk_root` 不是 `platform-tools` 子目录。本地配置优先于环境变量；修改后重启管理器。

## 设备列表为空

检查 avd_home 是否正确、目录内是否有 `.ini` 或 `*.avd/config.ini`。Android Studio 通常使用用户 `.android/avd`。镜像目录只含系统镜像，不等同于 AVD 目录。可以按部署文档运行 `tools/create_basic13.py` 创建实例。

## 启动失败、端口占用或重复实例

查看 `data/logs/manager-实例名.log` 和管理器日志。固定控制台端口必须是 5554–5680 的偶数；下一个奇数端口也必须空闲。重复配置会在启动前被拒绝。原生 emulator 自身还会检查 AVD 锁，避免同一数据目录重复写入。

自动端口分配会进行可用性检查，但检查到真正启动之间仍有竞争窗口；不要同时打开多个管理器去启动同一批 AVD。

## device offline / 身份待确认

运行 SDK 对应的 `adb.exe devices -l` 检查。等待系统启动，检查是否混用了多个 SDK 的 ADB。管理器不会仅凭端口号确认设备身份，也不会自动结束未知进程。

不要在其他设备工作时随意 `adb kill-server`。优先关闭明确对应的模拟器窗口，确认退出后再重新启动。

## 启动慢、黑屏或图形错误

执行 `emulator.exe -accel-check`；确认 BIOS/UEFI 虚拟化和 Windows Hypervisor Platform。检查内存、磁盘及 GPU 驱动。可在 AVD config.ini 中按 SDK 支持的值调整 `hw.gpu.mode` 后冷启动；修改配置可能使快照失效。

本项目没有保证特定秒数的冷启动性能。Quick Boot 恢复时间不能当作完整冷启动时间；新镜像、配置和模拟器更新后应重新测试。

## APK 安装失败

保留原始 adb 错误：`INSTALL_FAILED_NO_MATCHING_ABIS` 需要检查原生库架构；签名冲突需要使用相同签名的 APK 或在明确允许清除应用数据后自行处理旧包。管理器不会自动卸载应用、修改 APK 或绕过系统签名检查。

## Root 被拒绝

`adbd cannot run as root in production builds` 是镜像限制。需要时使用允许调试 Root 的 AOSP/userdebug 镜像。本工具不对镜像实施提权。

## 关闭异常或快照恢复失败

保留管理器日志、模拟器启动日志、SDK Emulator 版本及对应 AVD 配置。某次能够恢复快照，不代表此前异常退出已经定位。先用对应配置关闭 Quick Boot 做冷启动对照；不要直接删除用户数据。更换系统镜像或 AVD 配置后旧快照可能不再兼容。
