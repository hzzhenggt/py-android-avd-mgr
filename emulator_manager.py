"""py-android-avd-mgr: Windows AVD desktop manager, standard library only."""
import ctypes
from ctypes import wintypes
import datetime
import json
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from app_config import load_settings

BASE = Path(__file__).resolve().parent
SETTINGS = load_settings()
SDK = SETTINGS['sdk_root']
AVD_HOME = SETTINGS['avd_home']
DATA = SETTINGS['data_dir']
LOGS = DATA / 'logs'
SCREENSHOTS = DATA / 'screenshots'
ADB = SDK / 'platform-tools' / 'adb.exe'
EMU = SDK / 'emulator' / 'emulator.exe'
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
PORTS = SETTINGS['ports']
VERSIONS = {27: '8.1', 28: '9', 29: '10', 30: '11', 31: '12', 32: '12L', 33: '13', 34: '14', 35: '15', 36: '16'}


def reload_configuration():
    global SETTINGS, SDK, AVD_HOME, DATA, LOGS, SCREENSHOTS, ADB, EMU, PORTS
    SETTINGS = load_settings()
    SDK, AVD_HOME, DATA = (SETTINGS[key] for key in ('sdk_root', 'avd_home', 'data_dir'))
    LOGS, SCREENSHOTS = DATA / 'logs', DATA / 'screenshots'
    ADB, EMU = SDK / 'platform-tools/adb.exe', SDK / 'emulator/emulator.exe'
    PORTS = SETTINGS['ports']
    LOGS.mkdir(parents=True, exist_ok=True)


def run(args, timeout=15):
    result = subprocess.run([str(x) for x in args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout,
                            creationflags=HIDDEN)
    output = result.stdout.decode('utf-8', errors='replace').strip()
    if result.returncode:
        raise RuntimeError(output or '命令退出码 {}'.format(result.returncode))
    return output


def read_ini(path):
    result = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith(('#', ';')):
            key, value = line.split('=', 1)
            result[key.strip()] = value.strip()
    return result


def discover(home=None):
    home = Path(home) if home is not None else AVD_HOME
    devices = {}
    candidates = {p.parent.stem: (p, {}) for p in home.glob('*.avd/config.ini')}
    for pointer in sorted(home.glob('*.ini')):
        meta = read_ini(pointer)
        location = meta.get('path')
        if location:
            directory = Path(os.path.expandvars(location)).expanduser()
            if not directory.is_absolute():
                directory = home / directory
        elif meta.get('path.rel'):
            directory = home.parent / meta['path.rel']
        else:
            continue
        path = directory / 'config.ini'
        if path.is_file():
            candidates[pointer.stem] = (path, meta)
    for name, (path, meta) in sorted(candidates.items()):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', name):
            continue
        cfg = read_ini(path)
        image = cfg.get('image.sysdir.1', '')
        match = re.search(r'android-(\d+)', image + ' ' + meta.get('target', ''))
        api = int(match.group(1)) if match else 0
        devices[name] = dict(name=name, api=api, version=VERSIONS.get(api, '?'),
                             arch=cfg.get('hw.cpu.arch', '?'),
                             cpu=cfg.get('hw.cpu.ncore', '?'),
                             ram=cfg.get('hw.ramSize', '?'), path=path.parent,
                             port=PORTS.get(name), experimental=name in SETTINGS['experimental_avds'] or cfg.get('hw.cpu.arch') not in ('x86', 'x86_64'),
                             quickboot=cfg.get('manager.quickboot', str(SETTINGS['quickboot']).lower()) == 'true')
    return devices


def free_port(port):
    """Both the console port and the next ADB port must be available."""
    try:
        with socket.socket() as console, socket.socket() as transport:
            console.bind(('127.0.0.1', port))
            transport.bind(('127.0.0.1', port + 1))
        return True
    except OSError:
        return False


def allocate_port(preferred, used):
    candidates = [preferred] if preferred is not None else range(5554, 5682, 2)
    for port in candidates:
        if port not in used and free_port(port):
            return port
    raise RuntimeError('没有可用端口；请检查配置的控制台及相邻 ADB 端口。')


def verify_identity(serial, name):
    actual = run([ADB, '-s', serial, 'emu', 'avd', 'name']).splitlines()
    if not actual or actual[0].strip() != name:
        raise RuntimeError('设备身份与所选实例不一致，已取消操作；请刷新后重试。')


def launch_arguments(device, port):
    args = [str(EMU), '-avd', device['name'], '-port', str(port)]
    if not device['quickboot']:
        args.append('-no-snapshot')
    elif not (device['path'] / 'snapshots/default_boot/snapshot.pb').is_file():
        # First boot must initialize normally; keep snapshot saving enabled.
        args.append('-no-snapshot-load')
    return args


def focus_window(name, serial):
    """Focus an existing emulator window without launching another instance."""
    user32 = ctypes.windll.user32
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    found = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(hwnd) + 1)
            user32.GetWindowTextW(hwnd, title, len(title))
            port = serial.split('-')[-1] if serial else 'unmatched'
            if 'Android Emulator' in title.value and (name in title.value or port in title.value):
                found.append(hwnd)
        return True

    callback = callback_type(visit)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.EnumWindows(callback, 0)
    if not found:
        raise RuntimeError('未找到模拟器窗口；设备可能仍在启动，或以无窗口方式运行。')
    user32.ShowWindow(found[0], 9)
    user32.SetForegroundWindow(found[0])


class Manager:
    def __init__(self, root):
        self.root = root
        self.devices = discover()
        self.events = queue.Queue()
        self.states = {}
        self.serials = {}
        self.busy = set()
        self.starting = {}
        self.processes = {}
        self.refreshing = False
        self.avd_error = False
        self.next_refresh = 0
        self.closed = False
        self.environment_dialog = None
        self.search = tk.StringVar()
        self.labs = tk.BooleanVar(value=False)
        self.scale = root.winfo_fpixels('1i') / 96
        root.title('py-android-avd-mgr · Android 模拟器管理器')
        root.geometry('{}x{}'.format(round(1180 * self.scale), round(760 * self.scale)))
        root.minsize(round(960 * self.scale), round(640 * self.scale))
        root.configure(bg='#f4f6fa')
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.build()
        if not self.devices:
            self.log('未发现 AVD。请参阅 docs/DEPLOYMENT.md 创建实例，或配置 avd_home 后重新打开管理器。')
        self.render()
        self.root.after(100, self.drain)
        self.refresh()
        if not (ADB.is_file() and EMU.is_file()) and '--smoke' not in sys.argv:
            self.root.after(300, self.open_environment)

    def build(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Microsoft YaHei UI', 10), background='#f4f6fa')
        style.configure('TButton', padding=(13, 8), background='white', borderwidth=1)
        style.map('TButton', background=[('active', '#e9efff')])
        style.configure('Primary.TButton', background='#4169e1', foreground='white', borderwidth=0)
        style.map('Primary.TButton', background=[('active', '#3157cc'), ('disabled', '#a4b4df')])
        style.configure('Treeview', rowheight=round(44 * self.scale), background='white', fieldbackground='white',
                        foreground='#243049', borderwidth=0)
        style.configure('Treeview.Heading', padding=(8, 12), background='#edf1f8',
                        foreground='#626e85', font=('Microsoft YaHei UI', 10))
        style.map('Treeview', background=[('selected', '#e4edff')], foreground=[('selected', '#244bab')])
        header = tk.Frame(self.root, bg='#202d4a', height=round(100 * self.scale))
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text='ANDROID  /  多开管理器', bg='#202d4a', fg='white',
                 font=('Microsoft YaHei UI', 21, 'bold')).pack(anchor='w', padx=28, pady=(18, 2))
        tk.Label(header, text='本地设备 · 多版本测试 · 独立用户数据', bg='#202d4a', fg='#b7c6e5',
                 font=('Microsoft YaHei UI', 10)).pack(anchor='w', padx=30)
        body = ttk.Frame(self.root, padding=(26, 18))
        body.pack(fill='both', expand=True)
        top = ttk.Frame(body)
        top.pack(fill='x', pady=(0, 14))
        self.summary = ttk.Label(top, text='读取设备状态…', font=('Microsoft YaHei UI', 12, 'bold'))
        self.summary.pack(side='left')
        ttk.Button(top, text='环境 / 部署', command=self.open_environment).pack(side='left', padx=16)
        ttk.Checkbutton(top, text='显示实验环境', variable=self.labs, command=self.render).pack(side='right', padx=(12, 0))
        entry = ttk.Entry(top, textvariable=self.search, width=22)
        entry.pack(side='right')
        ttk.Label(top, text='搜索  ').pack(side='right')
        self.search.trace_add('write', lambda *_: self.render())
        toolbar = ttk.Frame(body)
        toolbar.pack(fill='x', pady=(0, 12))
        for title, action, primary in [
                ('▶  启动', 'start', True), ('■  停止', 'stop', False),
                ('打开画面', 'show', False), ('安装 APK', 'install', False),
                ('ADB Root', 'root', False), ('截图', 'screenshot', False)]:
            ttk.Button(toolbar, text=title, style='Primary.TButton' if primary else 'TButton',
                       command=lambda a=action: self.action(a)).pack(side='left', padx=(0, 8))
        ttk.Button(toolbar, text='刷新', command=self.refresh).pack(side='right')
        table_frame = ttk.Frame(body)
        table_frame.pack(fill='both', expand=True)
        columns = ('version', 'name', 'status', 'arch', 'spec', 'serial')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', selectmode='extended', height=5)
        for key, title, width in zip(columns, ['系统版本', '实例名称', '运行状态', '架构', '配置', 'ADB 设备'],
                                     [140, 175, 125, 95, 155, 175]):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=75, anchor='w', stretch=True)
        scroll = ttk.Scrollbar(table_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        for tag, color in [('online', '#14845b'), ('offline', '#bd7421'), ('busy', '#4169e1')]:
            self.tree.tag_configure(tag, foreground=color)
        self.tree.bind('<Double-1>', self.double_click)
        self.tree.bind('<<TreeviewSelect>>', self.selection_info)
        foot = ttk.Frame(body)
        foot.pack(fill='x', pady=(10, 10))
        self.detail = ttk.Label(foot, text='Ctrl / Shift 可多选，支持批量启动、停止和安装 APK。', foreground='#68758b')
        self.detail.pack(side='left')
        ttk.Button(foot, text='设备目录', command=self.open_folder).pack(side='right')
        log_header = ttk.Frame(body)
        log_header.pack(fill='x')
        ttk.Label(log_header, text='操作记录', foreground='#68758b').pack(side='left')
        ttk.Button(log_header, text='日志目录', command=lambda: os.startfile(str(LOGS))).pack(side='right')
        self.logbox = tk.Text(body, height=6, relief='flat', bg='#eaf0f7', fg='#42516c',
                              font=('Microsoft YaHei UI', 9), padx=12, pady=8, state='disabled')
        self.logbox.pack(fill='x', pady=(5, 0))
        LOGS.mkdir(parents=True, exist_ok=True)
        self.log('管理器已就绪。关闭管理器后，正在运行的模拟器会继续运行。')

    def log(self, message):
        line = '[{}] {}\n'.format(datetime.datetime.now().strftime('%H:%M:%S'), message)
        self.logbox.configure(state='normal')
        self.logbox.insert('end', line)
        self.logbox.see('end')
        self.logbox.configure(state='disabled')
        try:
            with (LOGS / 'manager.log').open('a', encoding='utf-8') as stream:
                stream.write(line)
        except OSError:
            pass

    def render(self):
        selected = set(self.tree.selection())
        shown = []
        for name, d in self.devices.items():
            if d['experimental'] and not self.labs.get():
                continue
            if self.search.get().lower() not in '{} Android {} API {}'.format(name, d['version'], d['api']).lower():
                continue
            shown.append(name)
        for name in self.tree.get_children():
            if name not in shown:
                self.tree.delete(name)
        for i, name in enumerate(shown):
            d = self.devices[name]
            state = self.states.get(name, '已停止')
            if name in self.busy:
                state = '操作中…'
            elif name in self.starting and name not in self.serials:
                state = '启动中…'
            serial = self.serials.get(name, 'emulator-{}'.format(d['port']) if d['port'] else '自动分配')
            tag = 'online' if state == '运行中' else 'offline' if '离线' in state else 'busy' if '…' in state else ''
            values = ('Android {} · {}'.format(d['version'], d['api']), name, state,
                      d['arch'], '{} 核 / {} MB'.format(d['cpu'], d['ram']), serial)
            if self.tree.exists(name):
                self.tree.item(name, values=values, tags=(tag,))
            else:
                self.tree.insert('', 'end', iid=name, values=values, tags=(tag,))
            self.tree.move(name, '', i)
        self.tree.selection_set([name for name in selected if self.tree.exists(name)])
        online = sum(s == '运行中' for s in self.states.values())
        self.summary.configure(text='设备列表  {} 个   ·   {} 个运行中'.format(len(shown), online))

    def selection_info(self, _=None):
        selected = self.tree.selection()
        if selected:
            suffix = ' · 实验环境请留意兼容性' if any(self.devices[n]['experimental'] for n in selected) else ''
            if len(selected) == 1:
                suffix += ' · ' + ('Quick Boot' if self.devices[selected[0]]['quickboot'] else '冷启动')
            self.detail.configure(text='已选择 {} 个设备{}'.format(len(selected), suffix))

    def refresh(self):
        if self.closed or self.refreshing:
            return
        try:
            self.devices = discover()
            self.avd_error = False
        except Exception as exc:
            if not self.avd_error:
                self.log('读取 AVD 配置失败：' + str(exc))
            self.avd_error = True
        if not ADB.is_file():
            self.next_refresh = time.monotonic() + 4
            self.render()
            return
        self.refreshing = True
        threading.Thread(target=self.poll, daemon=True).start()

    def poll(self):
        try:
            output = run([ADB, 'devices'], timeout=12)
            states, serials, occupied = {}, {}, set()
            for line in output.splitlines():
                parts = line.split()
                if len(parts) < 2 or not re.fullmatch(r'emulator-\d+', parts[0]):
                    continue
                serial, status = parts[:2]
                if serial.startswith('emulator-'):
                    occupied.add(int(serial.split('-')[1]))
                name = None
                if status == 'device' and serial.startswith('emulator-'):
                    try:
                        name = run([ADB, '-s', serial, 'emu', 'avd', 'name'], timeout=3).splitlines()[0]
                    except Exception:
                        pass
                if name is None and serial.startswith('emulator-'):
                    port = int(serial.split('-')[1])
                    unverified = next((n for n, p in PORTS.items() if p == port), None)
                    if unverified in self.devices:
                        states[unverified] = '离线 / 待确认'
                if name in self.devices:
                    serials[name] = serial
                    states[name] = '运行中' if status == 'device' else '离线 / ' + status
            self.events.put(('snapshot', (states, serials, occupied)))
        except Exception as exc:
            self.events.put(('poll_error', str(exc)))

    def drain(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == 'snapshot':
                    self.states, self.serials, self.occupied = payload
                    self.refreshing = False
                    for name in list(self.starting):
                        process = self.processes.get(name)
                        if name in self.serials:
                            self.starting.pop(name, None)
                        elif process is not None and process.poll() is not None:
                            self.starting.pop(name, None)
                            self.log('{}：启动进程已退出（{}），请查看启动日志。'.format(name, process.returncode))
                        elif time.time() - self.starting[name] > 240:
                            self.starting.pop(name, None)
                            self.log('{}：启动等待超时，请查看启动日志。'.format(name))
                    self.render()
                    self.next_refresh = time.monotonic() + 4
                elif kind == 'poll_error':
                    self.refreshing = False
                    self.log('状态读取失败：' + payload)
                    self.next_refresh = time.monotonic() + 8
                elif kind == 'log':
                    self.log(payload)
                elif kind == 'done':
                    name, message = payload
                    self.busy.discard(name)
                    self.log(message)
                    self.render()
                    self.refresh()
        except queue.Empty:
            pass
        if not self.closed:
            if not self.refreshing and time.monotonic() >= self.next_refresh:
                self.refresh()
            self.root.after(100, self.drain)

    def double_click(self, event):
        if self.tree.identify_region(event.x, event.y) == 'cell':
            selected = self.tree.selection()
            if selected:
                self.action('show' if selected[0] in self.serials else 'start')

    def action(self, action):
        names = list(self.tree.selection())
        if not names:
            messagebox.showinfo('选择设备', '请先在列表中选择一个或多个模拟器。', parent=self.root)
            return
        apk = None
        if action == 'install':
            apk = filedialog.askopenfilename(title='选择要安装的 APK', filetypes=[('Android APK', '*.apk')], parent=self.root)
            if not apk:
                return
        for name in names:
            if name in self.busy:
                continue
            self.busy.add(name)
            # All operation workers are serialized to avoid competing port allocation.
            self.jobs.put((name, action, apk, self.serials.get(name)))
        self.render()

    def work_loop(self):
        while True:
            name, action, apk, serial = self.jobs.get()
            try:
                self.operate(name, action, apk, serial)
                message = '{}：{}完成'.format(name, {'start': '启动请求', 'stop': '关闭请求', 'show': '打开画面',
                                                   'install': 'APK 安装', 'root': 'ADB Root', 'screenshot': '截图'}[action])
            except Exception as exc:
                message = '{}：{}'.format(name, exc)
            self.events.put(('done', (name, message)))

    def operate(self, name, action, apk, serial):
        d = self.devices[name]
        if action == 'start':
            if serial or name in self.starting:
                raise RuntimeError('设备已经运行、离线或正在启动，请先查看当前状态。')
            if d['arch'] not in ('x86', 'x86_64'):
                raise RuntimeError('此版本仅支持 Windows x64 上的 x86/x86_64 AVD，不启动 ARM 实验镜像。')
            log_path = LOGS / ('manager-' + name + '.log')
            env = os.environ.copy()
            env.update(ANDROID_HOME=str(SDK), ANDROID_SDK_ROOT=str(SDK), ANDROID_AVD_HOME=str(AVD_HOME))
            # Recheck actual identity immediately before launch; queued UI state can be stale.
            current = run([ADB, 'devices'])
            used = {int(p) for p in re.findall(r'emulator-(\d+)', current)}
            for current_serial in re.findall(r'emulator-\d+\s+device\b', current):
                current_serial = current_serial.split()[0]
                try:
                    if run([ADB, '-s', current_serial, 'emu', 'avd', 'name'], timeout=3).splitlines()[0] == name:
                        raise FileExistsError('设备已经运行，请刷新列表。')
                except FileExistsError:
                    raise
                except Exception:
                    pass
            used.update(p for n, p in self.reserved.items() if n in self.starting)
            port = allocate_port(d['port'], used)
            self.reserved[name] = port
            args = launch_arguments(d, port)
            with log_path.open('ab') as stream:
                process = subprocess.Popen(args, cwd=str(BASE), env=env, stdout=stream,
                                           stderr=subprocess.STDOUT, creationflags=HIDDEN)
            self.processes[name] = process
            self.starting[name] = time.time()
            return
        if not serial:
            raise RuntimeError('设备尚未连接，请先启动并等待 ADB 上线。')
        if action == 'stop':
            # Resolve identity again: never stop an unrelated AVD occupying a fixed port.
            verify_identity(serial, name)
            run([ADB, '-s', serial, 'emu', 'kill'])
        elif action == 'show':
            verify_identity(serial, name)
            focus_window(name, serial)
        else:
            verify_identity(serial, name)
            if action == 'install':
                result = run([ADB, '-s', serial, 'install', '-r', apk], timeout=240)
                if 'Success' not in result:
                    raise RuntimeError(result)
            elif action == 'root':
                result = run([ADB, '-s', serial, 'root'])
                self.events.put(('log', '{}：{}'.format(name, result)))
            elif action == 'screenshot':
                dest = SCREENSHOTS
                dest.mkdir(parents=True, exist_ok=True)
                filename = dest / ('{}-{}.png'.format(name, datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')))
                result = subprocess.run([str(ADB), '-s', serial, 'exec-out', 'screencap', '-p'],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, creationflags=HIDDEN)
                if result.returncode or not result.stdout.startswith(b'\x89PNG'):
                    raise RuntimeError('截图失败：' + result.stderr.decode('utf-8', errors='replace'))
                filename.write_bytes(result.stdout)
                self.events.put(('log', '截图已保存：' + str(filename)))

    def open_folder(self):
        names = self.tree.selection()
        folder = self.devices[names[0]]['path'] if names else AVD_HOME
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(str(folder))

    def close(self):
        if self.environment_dialog and self.environment_dialog.window.winfo_exists() and self.environment_dialog.busy:
            self.environment_dialog.close()
            return
        self.closed = True
        self.root.destroy()

    def open_environment(self):
        if self.environment_dialog and self.environment_dialog.window.winfo_exists():
            self.environment_dialog.window.lift()
            return
        if self.busy or self.starting:
            messagebox.showinfo('操作进行中', '请等待当前设备操作或启动完成后配置环境。', parent=self.root)
            return
        from setup_gui import EnvironmentDialog
        self.environment_dialog = EnvironmentDialog(self.root, self.environment_saved)

    def environment_saved(self):
        reload_configuration()
        self.devices = discover()
        self.states, self.serials = {}, {}
        self.render()
        self.refresh()

    def start_worker(self):
        self.jobs = queue.Queue()
        self.reserved = {}
        threading.Thread(target=self.work_loop, daemon=True).start()


def main():
    if '--check' in sys.argv:
        print(json.dumps({'sdk': str(SDK), 'adb_exists': ADB.exists(), 'emulator_exists': EMU.exists(),
                          'avd_home': str(AVD_HOME), 'data_dir': str(DATA),
                          'devices': [{k: v for k, v in d.items() if k != 'path'} for d in discover().values()]},
                         ensure_ascii=False, indent=2))
        return 0 if ADB.exists() and EMU.exists() else 1
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    if sys.platform != 'win32':
        messagebox.showerror('不支持的平台', '此版本支持 Windows x64 桌面，请参阅 README。', parent=root)
        root.destroy()
        return 1
    app = Manager(root)
    app.start_worker()
    if '--smoke' in sys.argv:
        if '--setup' in sys.argv:
            app.open_environment()
        root.after(1800, app.close)
    elif '--setup' in sys.argv:
        app.open_environment()
    root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
