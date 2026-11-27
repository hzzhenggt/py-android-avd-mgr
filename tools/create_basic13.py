"""Create a small Android 13 AVD from an already installed official SDK image."""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app_config import load_settings


def properties(path):
    return dict(line.split('=', 1) for line in path.read_text(encoding='utf-8-sig').splitlines()
                if '=' in line and not line.startswith('#'))


def create(settings, name='Basic_API33', image_dir=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', name):
        raise ValueError('AVD name must use 1-80 ASCII letters, digits, dots, underscores or hyphens')
    image = Path(image_dir).resolve() if image_dir else settings['sdk_root'] / 'system-images/android-33/default/x86_64'
    required = ('source.properties', 'system.img', 'vendor.img', 'userdata.img', 'kernel-ranchu', 'ramdisk.img')
    if not all((image / f).is_file() for f in required):
        raise ValueError('Install system-images;android-33;default;x86_64 with SDK Manager first; see docs/DEPLOYMENT.md')
    props = properties(image / 'source.properties')
    if props.get('AndroidVersion.ApiLevel') != '33' or props.get('SystemImage.Abi') != 'x86_64' or props.get('SystemImage.TagId') != 'default':
        raise ValueError('Expected an Android 13 default/AOSP x86_64 system image')
    home = settings['avd_home']
    directory, pointer = home / (name + '.avd'), home / (name + '.ini')
    if directory.exists() or pointer.exists():
        raise FileExistsError('AVD already exists; no configuration or data was changed: ' + name)
    home.mkdir(parents=True, exist_ok=True)
    directory.mkdir()
    config = dict(AvdId=name, **{
        'PlayStore.enabled': 'false', 'abi.type': 'x86_64',
        'avd.ini.displayname': 'Android 13 Basic', 'avd.ini.encoding': 'UTF-8',
        'disk.dataPartition.size': '4G', 'hw.cpu.arch': 'x86_64', 'hw.cpu.ncore': '4',
        'hw.device.manufacturer': 'Generic', 'hw.device.name': 'basic_android13',
        'hw.gpu.enabled': 'yes', 'hw.gpu.mode': 'auto', 'hw.keyboard': 'yes',
        'hw.lcd.density': '320', 'hw.lcd.height': '1600', 'hw.lcd.width': '720',
        'hw.mainKeys': 'no', 'hw.ramSize': '2048', 'hw.camera.back': 'none',
        'hw.camera.front': 'none', 'image.sysdir.1': str(image) + '/',
        'tag.display': 'Default Android System Image', 'tag.id': 'default',
        'fastboot.forceColdBoot': 'no', 'fastboot.forceFastBoot': 'no',
        'showDeviceFrame': 'no', 'manager.quickboot': 'true'})
    (directory / 'config.ini').write_text(''.join('{}={}\n'.format(k, v) for k, v in config.items()), encoding='utf-8')
    pointer.write_text('avd.ini.encoding=UTF-8\npath={}\ntarget=android-33\n'.format(directory), encoding='utf-8')
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='Basic_API33')
    parser.add_argument('--image-dir', type=Path, help='Existing official AOSP API 33 x86_64 image directory')
    args = parser.parse_args()
    print('Created: ' + str(create(load_settings(), args.name, args.image_dir)))


if __name__ == '__main__':
    main()
