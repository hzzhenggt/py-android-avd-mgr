"""Environment deployment dialog. All network and filesystem work runs off Tk's thread."""
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from app_config import PROJECT, load_settings, save_settings
import environment_setup as setup


class EnvironmentDialog:
    def __init__(self, parent, on_saved=lambda: None):
        self.parent, self.on_saved = parent, on_saved
        self.window = tk.Toplevel(parent)
        self.window.title('环境与快速部署 · py-android-avd-mgr')
        scale = parent.winfo_fpixels('1i') / 96
        self.window.geometry('{}x{}'.format(round(1000 * scale), round(780 * scale)))
        self.window.minsize(round(880 * scale), round(700 * scale))
        self.window.transient(parent)
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.window.grab_set()
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        settings = load_settings()
        self.paths = {key: tk.StringVar(value=str(settings[key])) for key in ('sdk_root', 'avd_home', 'data_dir')}
        self.proxy_mode = tk.StringVar(value=settings['download_proxy']['mode'])
        self.proxy_url = tk.StringVar(value=settings['download_proxy']['url'])
        self.avd_name = tk.StringVar(value='Basic_API33')
        self.image_dir = tk.StringVar()
        self.make_avd = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value='先检查环境，选择手动部署或自动部署。')
        body = ttk.Frame(self.window, padding=18)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='环境与快速部署', font=('Microsoft YaHei UI', 16, 'bold')).pack(anchor='w', pady=(0, 8))
        form = ttk.LabelFrame(body, text='本地路径与 Google 下载代理', padding=10)
        form.pack(fill='x')
        for row, (key, label) in enumerate((('sdk_root', 'SDK 目录'), ('avd_home', 'AVD 目录'), ('data_dir', '下载 / 日志目录'))):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky='w', padx=(0, 10), pady=3)
            ttk.Entry(form, textvariable=self.paths[key]).grid(row=row, column=1, sticky='ew')
            ttk.Button(form, text='浏览', command=lambda k=key: self.browse(self.paths[k])).grid(row=row, column=2, padx=(8, 0))
        proxy = ttk.Frame(form)
        proxy.grid(row=3, column=0, columnspan=3, sticky='ew', pady=(7, 0))
        ttk.Label(proxy, text='下载代理').pack(side='left', padx=(0, 12))
        ttk.Combobox(proxy, textvariable=self.proxy_mode, values=('system', 'direct', 'custom'), state='readonly', width=10).pack(side='left')
        ttk.Entry(proxy, textvariable=self.proxy_url, width=36).pack(side='left', fill='x', expand=True, padx=8)
        ttk.Label(proxy, text='custom 示例 http://127.0.0.1:7890').pack(side='left')
        form.columnconfigure(1, weight=1)
        notebook = ttk.Notebook(body)
        notebook.pack(fill='both', expand=True, pady=10)
        auto, manual, diagnostics = (ttk.Frame(notebook, padding=12) for _ in range(3))
        notebook.add(auto, text='自动部署')
        notebook.add(manual, text='手动部署')
        notebook.add(diagnostics, text='环境检查')
        ttk.Label(auto, text='Python 直接安装官方 Windows x64 工具和 Android 13 AOSP 镜像，无需 Java / Android Studio。', wraplength=1200).pack(anchor='w')
        ttk.Label(auto, text='先读取部署计划与官方条款，接受后下载、校验并安装；已有组件不会覆盖。', wraplength=1200).pack(anchor='w', pady=(4, 12))
        avd = ttk.Frame(auto)
        avd.pack(fill='x')
        ttk.Checkbutton(avd, text='同时创建 AVD', variable=self.make_avd).pack(side='left')
        ttk.Entry(avd, textvariable=self.avd_name, width=25).pack(side='left', padx=10)
        ttk.Label(avd, text='4 核 / 2 GB / 720×1600 / Quick Boot').pack(side='left')
        ttk.Button(auto, text='读取计划并自动部署…', style='Primary.TButton', command=self.prepare).pack(anchor='w', pady=14)
        ttk.Label(auto, text='下载可能需要数 GB 空间。虚拟化、Windows 功能及重启由用户按检查结果处理。', wraplength=1200).pack(anchor='w')
        ttk.Label(manual, text='1. 通过 Android Studio SDK Manager 或官方命令行工具安装 SDK 和镜像。\n2. 在上方选择已有 SDK / AVD 目录，保存配置并检查。\n3. 如需基础实例，选择镜像目录后点击“创建 AVD”。', wraplength=1200).pack(anchor='w')
        row = ttk.Frame(manual)
        row.pack(fill='x', pady=9)
        ttk.Button(row, text='SDK 官方下载页', command=lambda: webbrowser.open('https://developer.android.com/studio#command-tools')).pack(side='left')
        ttk.Button(row, text='快速部署文档', command=self.open_guide).pack(side='left', padx=7)
        ttk.Button(row, text='生成 sdkmanager 命令', command=self.commands).pack(side='left')
        row = ttk.Frame(manual)
        row.pack(fill='x')
        ttk.Label(row, text='已有 API 33 AOSP 镜像（可选）').pack(side='left')
        ttk.Entry(row, textvariable=self.image_dir).pack(side='left', fill='x', expand=True, padx=8)
        ttk.Button(row, text='浏览', command=lambda: self.browse(self.image_dir)).pack(side='left')
        ttk.Button(manual, text='创建 / 保留基础 AVD', command=self.create_avd).pack(anchor='w', pady=9)
        row = ttk.Frame(manual)
        row.pack(fill='x')
        ttk.Label(row, text='实例名称').pack(side='left')
        ttk.Entry(row, textvariable=self.avd_name, width=26).pack(side='left', padx=8)
        ttk.Label(diagnostics, text='检查工具、基础镜像和路径，并调用 emulator -accel-check 检查虚拟化加速。', wraplength=1200).pack(anchor='w')
        ttk.Label(diagnostics, text='基础镜像项检查标准 SDK 目录；外部镜像目录中的已有 AVD 可在手动部署页接入。', wraplength=1200).pack(anchor='w', pady=(4, 0))
        ttk.Button(diagnostics, text='运行环境检查', command=self.inspect).pack(anchor='w', pady=10)
        ttk.Button(diagnostics, text='测试 Google 元数据连接', command=self.test_network).pack(anchor='w')
        controls = ttk.Frame(body)
        controls.pack(fill='x')
        ttk.Button(controls, text='保存并应用配置', command=self.save).pack(side='left')
        ttk.Button(controls, text='取消当前操作', command=self.cancel.set).pack(side='left', padx=8)
        ttk.Label(controls, textvariable=self.status).pack(side='left')
        self.bar = ttk.Progressbar(body, mode='determinate', maximum=100)
        self.bar.pack(fill='x', pady=8)
        log_frame = ttk.Frame(body)
        log_frame.pack(fill='both', expand=False)
        self.logbox = tk.Text(log_frame, height=7, wrap='word', state='disabled', font=('Microsoft YaHei UI', 9))
        scrollbar = ttk.Scrollbar(log_frame, orient='vertical', command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        self.logbox.pack(fill='both', expand=True)
        self.window.after(100, self.drain)

    def browse(self, variable):
        path = filedialog.askdirectory(parent=self.window, initialdir=variable.get() if Path(variable.get()).is_dir() else None)
        if path:
            variable.set(path)

    def get_settings(self):
        settings = load_settings()
        # Validation and variable access remain on Tk's thread.
        from app_config import expand_path, validate_proxy
        for key, variable in self.paths.items():
            value = variable.get().strip()
            if not value:
                raise ValueError('请填写 ' + key)
            settings[key] = expand_path(value, PROJECT)
        settings['download_proxy'] = validate_proxy({'mode': self.proxy_mode.get(), 'url': self.proxy_url.get()})
        return settings

    def append(self, message):
        self.logbox.configure(state='normal')
        self.logbox.insert('end', str(message) + '\n')
        self.logbox.see('end')
        self.logbox.configure(state='disabled')
        try:
            directory = load_settings()['data_dir'] / 'logs'
            directory.mkdir(parents=True, exist_ok=True)
            with (directory / 'deployment.log').open('a', encoding='utf-8') as stream:
                stream.write(str(message) + '\n')
        except OSError:
            pass

    def save(self):
        if self.busy:
            return None
        try:
            settings = self.get_settings()
            changes = {key: str(settings[key]) for key in self.paths}
            changes['download_proxy'] = settings['download_proxy']
            save_settings(changes)
            self.on_saved()
            self.append('本地配置已保存并应用。')
            return settings
        except Exception as exc:
            messagebox.showerror('配置错误', str(exc), parent=self.window)
            return None

    def task(self, label, function, callback=None):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()
        self.status.set(label)
        self.bar.configure(mode='indeterminate')
        self.bar.start(12)

        def work():
            try:
                result = function()
                setup.check_cancel(self.cancel)
                self.events.put(('done', (result, callback)))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def log(self, message):
        self.events.put(('log', message))

    def progress(self, package, current, total):
        self.events.put(('progress', (package, current, total)))

    def prepare(self):
        settings = self.save()
        if settings is None:
            return
        name, make_avd = self.avd_name.get().strip(), self.make_avd.get()
        import re
        if make_avd and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', name):
            messagebox.showerror('实例名称', '请使用字母、数字、点、下划线或短横线，最长 80 字符。', parent=self.window)
            return
        self.task('读取官方计划…', lambda: setup.plan_deployment(settings, self.log, self.cancel),
                  lambda plan: self.review(settings, plan, name, make_avd))

    def review(self, settings, plan, name, make_avd):
        def begin():
            self.task('部署中…', lambda: setup.deploy(settings, plan, True, name, make_avd, self.log, self.progress, self.cancel), self.deployed)
        if not plan:
            begin()
            return
        dialog = tk.Toplevel(self.window)
        dialog.title('部署计划与官方组件条款')
        dialog.geometry('920x700')
        dialog.transient(self.window)
        dialog.grab_set()
        total = sum(item['size'] for item in plan) / 1024**2
        ttk.Label(dialog, text='将下载 {:.0f} MiB；安装到 {}'.format(total, settings['sdk_root']), wraplength=870).pack(anchor='w', padx=14, pady=12)
        frame = ttk.Frame(dialog, padding=(14, 0))
        frame.pack(fill='both', expand=True)
        text = tk.Text(frame, wrap='word', font=('Microsoft YaHei UI', 9))
        scrollbar = ttk.Scrollbar(frame, orient='vertical', command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        text.pack(fill='both', expand=True)
        for item in plan:
            text.insert('end', '{} {} ({:.0f} MiB)\n'.format(item['package'], item['revision'], item['size']/1024**2))
        for key, value in setup.license_texts(plan).items():
            text.insert('end', '\n===== {} =====\n{}\n'.format(key, value))
        text.configure(state='disabled')
        buttons = ttk.Frame(dialog, padding=14)
        buttons.pack(fill='x')

        def dismiss():
            dialog.destroy()
            self.window.grab_set()

        def accept():
            dismiss()
            begin()
        ttk.Button(buttons, text='接受条款并安装', command=accept).pack(side='right')
        ttk.Button(buttons, text='取消', command=dismiss).pack(side='right', padx=8)
        dialog.protocol('WM_DELETE_WINDOW', dismiss)

    def deployed(self, report):
        self.on_saved()
        self.append(json.dumps(report, ensure_ascii=False, indent=2))
        self.append('部署完成。回到管理器点击启动，继续验证桌面和功能。')

    def inspect(self):
        settings = self.save()
        if settings is not None:
            def inspect():
                self.log(json.dumps(setup.inspect_environment(settings), ensure_ascii=False, indent=2))
                return setup.check_acceleration(settings)
            self.task('检查环境…', inspect, self.append)

    def test_network(self):
        settings = self.save()
        if settings is not None:
            self.task('测试 Google 连接…', lambda: setup.fetch_metadata(setup.REPOSITORY + 'repository2-1.xml', settings['download_proxy']),
                      lambda _: self.append('Google 官方元数据连接成功，代理策略已用于本次请求。'))

    def commands(self):
        try:
            text = setup.sdkmanager_commands(self.get_settings())
            self.append('以下命令需要已安装 Command-line Tools 和 Java；在 PowerShell 中执行：\n' + text)
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
            self.append('命令已复制到剪贴板。')
        except Exception as exc:
            messagebox.showerror('命令生成失败', str(exc), parent=self.window)

    def create_avd(self):
        settings = self.save()
        if settings is not None:
            name, image = self.avd_name.get().strip(), self.image_dir.get().strip() or None
            self.task('创建 AVD…', lambda: str(setup.create_or_keep(settings, name, image, self.log)),
                      lambda result: (self.append(result), self.on_saved()))

    def open_guide(self):
        os.startfile(str(PROJECT / 'docs/QUICKSTART.md'))

    def drain(self):
        if not self.window.winfo_exists():
            return
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == 'log':
                    self.append(payload)
                elif kind == 'progress':
                    package, count, total = payload
                    self.bar.stop()
                    self.bar.configure(mode='determinate', value=100*count/total)
                    self.status.set('{} {:.0f}%'.format(package, 100*count/total))
                else:
                    self.busy = False
                    self.bar.stop()
                    self.bar.configure(mode='determinate', value=0 if kind == 'error' else 100)
                    self.status.set('操作失败 / 已取消' if kind == 'error' else '操作完成')
                    if kind == 'error':
                        self.append(payload)
                        self.on_saved()
                    else:
                        result, callback = payload
                        if callback:
                            callback(result)
        except queue.Empty:
            pass
        self.window.after(100, self.drain)

    def close(self):
        if self.busy:
            self.cancel.set()
            self.status.set('正在取消，请等待当前网络读取结束…')
            return
        self.window.destroy()
