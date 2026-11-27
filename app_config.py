"""Portable local settings. No SDK binaries or device data are bundled."""
import json
import os
from pathlib import Path
import shutil
from urllib.parse import urlsplit

PROJECT = Path(__file__).resolve().parent


def validate_proxy(value):
    if not isinstance(value, dict) or value.get('mode', 'system') not in ('system', 'direct', 'custom'):
        raise ValueError('download_proxy.mode must be system, direct or custom')
    mode, url = value.get('mode', 'system'), value.get('url', '')
    if not isinstance(url, str):
        raise ValueError('download_proxy.url must be a string')
    url = url.strip()
    if mode == 'custom':
        parsed = urlsplit(url)
        if parsed.scheme != 'http' or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
            raise ValueError('Use an HTTP proxy URL such as http://127.0.0.1:7890, without credentials or a path')
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError('Invalid proxy port')
    return {'mode': mode, 'url': url if mode == 'custom' else ''}


def expand_path(value, base):
    path = Path(os.path.expandvars(str(value))).expanduser()
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def load_settings(path=None, environ=None):
    env = os.environ if environ is None else environ
    path = Path(path) if path else PROJECT / 'config.local.json'
    base = path.resolve().parent
    data = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError('Configuration must be a JSON object')
    for key in ('sdk_root', 'avd_home', 'data_dir'):
        if key in data and not isinstance(data[key], str):
            raise ValueError(key + ' must be a path string')
    sdk = data.get('sdk_root') or env.get('ANDROID_HOME') or env.get('ANDROID_SDK_ROOT')
    if not sdk:
        on_path = shutil.which('adb.exe')
        sdk = str(Path(on_path).parent.parent) if on_path else str(Path(env.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'Android' / 'Sdk')
    avds = data.get('avd_home') or env.get('ANDROID_AVD_HOME') or str(Path.home() / '.android' / 'avd')
    ports = data.get('ports', {})
    if not isinstance(ports, dict):
        raise ValueError('ports must map AVD names to even console ports')
    for name, port in ports.items():
        if not isinstance(name, str) or type(port) is not int or port < 5554 or port > 5680 or port % 2:
            raise ValueError('ports values must be even integers from 5554 through 5680')
    if len(set(ports.values())) != len(ports):
        raise ValueError('Each configured AVD must have a distinct console port')
    hidden = data.get('experimental_avds', [])
    if not isinstance(hidden, list) or not all(isinstance(name, str) for name in hidden):
        raise ValueError('experimental_avds must be a list of AVD names')
    quickboot = data.get('quickboot', True)
    if type(quickboot) is not bool:
        raise ValueError('quickboot must be true or false')
    return dict(sdk_root=expand_path(sdk, base), avd_home=expand_path(avds, base),
                data_dir=expand_path(data.get('data_dir') or 'data', base), ports=ports,
                experimental_avds=hidden, quickboot=quickboot,
                download_proxy=validate_proxy(data.get('download_proxy', {})))


def save_settings(changes, path=None):
    """Validate and atomically merge local settings without losing unrelated keys."""
    path = Path(path) if path else PROJECT / 'config.local.json'
    original = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}
    original.update(changes)
    encoded = json.dumps(original, ensure_ascii=False, indent=2) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', prefix='.avd-config-', dir=path.parent,
                                     encoding='utf-8', delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(encoded)
    try:
        load_settings(temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
