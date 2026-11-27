"""Official Google package deployment shared by the GUI and CLI (stdlib only)."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import shutil
import stat
import subprocess
import tempfile
import re
import time
from urllib.parse import urljoin, urlsplit
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from app_config import validate_proxy
from tools.create_basic13 import create

REPOSITORY = 'https://dl.google.com/android/repository/'
SYSTEM_REPOSITORY = REPOSITORY + 'sys-img/android/'
IMAGE_PACKAGE = 'system-images;android-33;default;x86_64'
REQUIRED_IMAGE = ('source.properties', 'system.img', 'vendor.img', 'userdata.img', 'kernel-ranchu', 'ramdisk.img')
COMPONENTS = (
    ('platform-tools', 'platform-tools', ('adb.exe',), REPOSITORY, 'repository2-1.xml'),
    ('emulator', 'emulator', ('emulator.exe',), REPOSITORY, 'repository2-1.xml'),
    (IMAGE_PACKAGE, 'system-images/android-33/default/x86_64', REQUIRED_IMAGE, SYSTEM_REPOSITORY, 'sys-img2-3.xml'),
)


class Cancelled(RuntimeError):
    pass


class ExplicitProxyHandler(urllib.request.ProxyHandler):
    """An explicit proxy must not be bypassed by NO_PROXY or registry exceptions."""
    def proxy_open(self, request, proxy, protocol):
        parsed = urlsplit(proxy)
        original = request.type
        request.set_proxy(parsed.netloc, parsed.scheme)
        if original == request.type or original == 'https':
            return None
        return self.parent.open(request, timeout=request.timeout)


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled('操作已取消；已完成的组件保留，未完成的组件未发布。')


def opener_for(proxy):
    proxy = validate_proxy(proxy)
    if proxy['mode'] == 'direct':
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if proxy['mode'] == 'custom':
        return urllib.request.build_opener(ExplicitProxyHandler({'http': proxy['url'], 'https': proxy['url']}))
    return urllib.request.build_opener()


def official_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname != 'dl.google.com' or not parsed.path.startswith('/android/repository/'):
        raise ValueError('Only HTTPS Google Android repository resources are accepted')
    return url


def fetch_metadata(url, proxy):
    request = urllib.request.Request(official_url(url), headers={'User-Agent': 'py-android-avd-mgr/0.2'})
    with opener_for(proxy).open(request, timeout=30) as response:
        official_url(response.geturl())
        data = response.read(16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024:
        raise ValueError('Repository metadata is too large')
    return ET.fromstring(data)


def resolve_package(root, package, base):
    candidates = []
    for item in root:
        if item.tag.rsplit('}', 1)[-1] != 'remotePackage' or item.get('path') != package:
            continue
        channel = item.find('channelRef')
        if channel is not None and channel.get('ref') != 'channel-0':
            continue
        revision = tuple(int(item.findtext('revision/' + part, '0')) for part in ('major', 'minor', 'micro'))
        for archive in item.findall('archives/archive'):
            if archive.findtext('host-os') not in (None, 'windows') or archive.findtext('host-bits') not in (None, '64'):
                continue
            complete = archive.find('complete')
            if complete is not None:
                candidates.append((revision, item, complete))
    if not candidates:
        raise ValueError('No stable Windows x64 archive found: ' + package)
    revision, item, complete = max(candidates, key=lambda candidate: candidate[0])
    checksum = complete.find('checksum')
    algorithm = checksum.get('type', 'sha1').lower().replace('-', '')
    if algorithm not in ('sha1', 'sha256'):
        raise ValueError('Unsupported official archive checksum')
    checksum_text = checksum.text.strip().lower()
    if not re.fullmatch('[0-9a-f]{' + str(40 if algorithm == 'sha1' else 64) + '}', checksum_text):
        raise ValueError('Invalid official archive checksum')
    license_refs = [node.get('ref') for node in item.findall('uses-license')]
    licenses = {node.get('id'): ''.join(node.itertext()) for node in root if node.tag.rsplit('}', 1)[-1] == 'license'}
    if not license_refs or any(ref not in licenses for ref in license_refs):
        raise ValueError('Official package license text is missing')
    return dict(package=package, revision='.'.join(map(str, revision)),
                url=official_url(urljoin(base, complete.findtext('url'))), size=int(complete.findtext('size')),
                algorithm=algorithm, checksum=checksum_text,
                licenses={ref: licenses[ref] for ref in license_refs})


def license_texts(plan):
    result = {}
    for item in plan:
        for reference, text in item['licenses'].items():
            key = reference + ' [' + hashlib.sha256(text.encode('utf-8')).hexdigest()[:12] + ']'
            result[key] = text
    return result


def plan_deployment(settings, log=print, cancel=None):
    roots, plan = {}, []
    for package, relative, required, base, metadata in COMPONENTS:
        check_cancel(cancel)
        target = settings['sdk_root'] / relative
        if all((target / file).is_file() for file in required):
            log('已就绪，保留：' + package)
            continue
        if target.exists():
            raise FileExistsError('组件目录存在但不完整，不会覆盖：{}。请改用空 SDK 目录或手动修复。'.format(target))
        url = base + metadata
        if url not in roots:
            log('读取 Google 官方元数据：' + metadata)
            roots[url] = fetch_metadata(url, settings['download_proxy'])
        item = resolve_package(roots[url], package, base)
        item.update(relative=relative, required=list(required))
        plan.append(item)
    check_cancel(cancel)
    return plan


def valid_archive(path, item):
    if not path.is_file() or path.stat().st_size != item['size']:
        return False
    digest = hashlib.new(item['algorithm'])
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest() == item['checksum']


def download_archive(item, settings, log=print, progress=None, cancel=None):
    cache = settings['data_dir'] / 'downloads'
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (item['checksum'] + '-' + Path(urlsplit(item['url']).path).name)
    if valid_archive(path, item):
        log('复用已校验缓存：' + item['package'])
        return path
    if shutil.disk_usage(cache).free < item['size'] + 256 * 1024 * 1024:
        raise RuntimeError('下载缓存所在磁盘空间不足')
    partial = path.with_suffix(path.suffix + '.part')
    count, last = 0, 0
    request = urllib.request.Request(official_url(item['url']), headers={'User-Agent': 'py-android-avd-mgr/0.2'})
    with opener_for(settings['download_proxy']).open(request, timeout=30) as response, partial.open('wb') as stream:
        official_url(response.geturl())
        while True:
            check_cancel(cancel)
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > item['size']:
                raise ValueError('Archive exceeds official size')
            stream.write(chunk)
            if time.monotonic() - last > (0.2 if progress else 5):
                if progress:
                    progress(item['package'], count, item['size'])
                else:
                    log('下载 {}：{:.0f}% ({:.0f}/{:.0f} MiB)'.format(item['package'], 100*count/item['size'], count/1024**2, item['size']/1024**2))
                last = time.monotonic()
    if not valid_archive(partial, item):
        raise ValueError('下载大小或官方校验和不匹配：' + item['package'])
    partial.replace(path)
    log('大小和官方 {} 校验通过：{}'.format(item['algorithm'].upper(), item['package']))
    return path


def install_archive(archive, item, settings, log=print, cancel=None):
    if not valid_archive(Path(archive), item):
        raise ValueError('Refusing to extract an unverified archive')
    log('校验完成，正在解压并发布组件：' + item['package'])
    sdk = settings['sdk_root'].resolve()
    target = (sdk / item['relative']).resolve()
    if sdk not in target.parents:
        raise ValueError('Package destination escapes SDK root')
    if target.exists():
        raise FileExistsError('安装期间目标目录已出现，已停止以避免覆盖：' + str(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    check_cancel(cancel)
    # Staging lives under the verified SDK destination; rename publishes a complete component.
    with tempfile.TemporaryDirectory(prefix='.avd-install-', dir=target.parent) as staging:
        staging = Path(staging).resolve()
        if sdk not in staging.parents:
            raise ValueError('Staging directory escapes SDK root')
        with zipfile.ZipFile(archive) as bundle:
            names = set()
            members = bundle.infolist()
            if shutil.disk_usage(target.parent).free < sum(member.file_size for member in members) + 256 * 1024 * 1024:
                raise RuntimeError('SDK 所在磁盘空间不足，无法安全解压')
            for member in members:
                name = member.filename.replace('\\', '/')
                parts = PurePosixPath(name)
                key = str(parts).rstrip('/').casefold()
                if parts.is_absolute() or '..' in parts.parts or ':' in name or stat.S_ISLNK(member.external_attr >> 16):
                    raise ValueError('Unsafe ZIP member')
                if key in names:
                    raise ValueError('Duplicate ZIP member')
                names.add(key)
                destination = (staging / name).resolve()
                if staging not in destination.parents:
                    raise ValueError('ZIP member escapes staging')
                check_cancel(cancel)
                if member.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                else:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with bundle.open(member) as source, destination.open('wb') as output:
                        while True:
                            check_cancel(cancel)
                            chunk = source.read(1024 * 1024)
                            if not chunk:
                                break
                            output.write(chunk)
        # Official archives use one top-level package directory, e.g. emulator or x86_64.
        folders = [entry for entry in staging.iterdir() if entry.is_dir()]
        matches = [folder for folder in folders if all((folder / name).is_file() for name in item['required'])]
        if len(matches) != 1:
            raise ValueError('Official archive has an unexpected package layout')
        check_cancel(cancel)
        if target.exists():
            raise FileExistsError('Target appeared during install; no overwrite performed')
        matches[0].rename(target)
    log('组件安装完成：' + item['package'])


def deploy(settings, plan, accept_licenses=False, name='Basic_API33', make_avd=True,
           log=print, progress=None, cancel=None):
    if plan and not accept_licenses:
        raise PermissionError('请先阅读并接受本次官方组件的许可条款。')
    for item in plan:
        check_cancel(cancel)
        log('下载/安装：{} {}'.format(item['package'], item['revision']))
        archive = download_archive(item, settings, log, progress, cancel)
        install_archive(archive, item, settings, log, cancel)
        receipts = settings['data_dir'] / 'install-receipts'
        receipts.mkdir(parents=True, exist_ok=True)
        receipt = {key: value for key, value in item.items() if key != 'licenses'}
        receipt['accepted_license_sha256'] = {key: hashlib.sha256(text.encode('utf-8')).hexdigest() for key, text in item['licenses'].items()}
        (receipts / (item['checksum'] + '.json')).write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    check_cancel(cancel)
    if make_avd:
        create_or_keep(settings, name, log=log)
    report = inspect_environment(settings)
    if not report['adb'] or not report['emulator'] or not report['image']:
        raise RuntimeError('部署检查未通过，请检查组件和日志。')
    log('SDK 与 Android 13 基础镜像就绪；虚拟化和实际启动请继续验收。')
    return report


def create_or_keep(settings, name='Basic_API33', image_dir=None, log=print):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', name):
        raise ValueError('AVD 名称只能包含字母、数字、点、下划线和短横线，最长 80 字符。')
    directory = settings['avd_home'] / (name + '.avd')
    pointer = settings['avd_home'] / (name + '.ini')
    if (directory / 'config.ini').is_file() and pointer.is_file():
        log('保留现有同名 AVD：' + name)
        return directory
    directory = create(settings, name=name, image_dir=image_dir)
    log('AVD 已创建：' + name)
    return directory


def inspect_environment(settings):
    sdk = settings['sdk_root']
    existing = sdk
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    return dict(python=platform.python_version(), host_arch=platform.machine(),
                sdk_root=str(sdk), avd_home=str(settings['avd_home']), sdk_free_bytes=shutil.disk_usage(existing).free,
                adb=(sdk / 'platform-tools/adb.exe').is_file(),
                emulator=(sdk / 'emulator/emulator.exe').is_file(),
                image=all((sdk / 'system-images/android-33/default/x86_64' / f).is_file() for f in REQUIRED_IMAGE),
                proxy_mode=settings['download_proxy']['mode'])


def check_acceleration(settings):
    executable = settings['sdk_root'] / 'emulator/emulator.exe'
    if not executable.is_file():
        return 'Emulator 未安装，无法检查硬件加速。'
    result = subprocess.run([str(executable), '-accel-check'], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=20,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return result.stdout.decode('utf-8', errors='replace').strip()


def sdkmanager_commands(settings):
    def quote(value):
        return "'" + str(value).replace("'", "''") + "'"
    tool = settings['sdk_root'] / 'cmdline-tools/latest/bin/sdkmanager.bat'
    proxy = settings['download_proxy']
    flags = []
    if proxy['mode'] == 'custom':
        url = urlsplit(proxy['url'])
        flags = ['--proxy=http', '--proxy_host=' + url.hostname, '--proxy_port=' + str(url.port or 80)]
    prefix = '& ' + quote(tool) + ' ' + quote('--sdk_root=' + str(settings['sdk_root']))
    if flags:
        prefix += ' ' + ' '.join(quote(flag) for flag in flags)
    return prefix + ' --licenses\n' + prefix + " 'platform-tools' 'emulator' '" + IMAGE_PACKAGE + "'\n"
