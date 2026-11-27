# 贡献指南

项目保持 Python 标准库运行依赖，面向 Windows x64 桌面。建议使用 Python 3.10+ 的独立虚拟环境开发。

```powershell
python -m unittest discover -s tests -v
python -m py_compile app_config.py emulator_manager.py environment_setup.py setup_gui.py tools/create_basic13.py tools/setup_environment.py
python emulator_manager.py --smoke
python emulator_manager.py --smoke --setup
```

涉及实际启动或 ADB 修改操作时，请使用自己的独立测试 AVD。不要让自动化测试操作开发者已有设备。GUI 布局变更应检查 Windows 高 DPI、最小窗口及空列表，后台命令应通过事件队列回传结果。

提交内容应只包括源码、测试、通用文档和必要的可再分发素材。不要提交 SDK、系统镜像、APK、AVD 数据、运行日志、账号信息、签名密钥或 config.local.json。报告问题时请说明 Windows/Python/Emulator 版本、实际操作和已脱敏的错误。

PR 说明请区分单元测试、GUI 冒烟检查、真实 AVD 测试和真实设备测试，列明尚未验证的行为。
