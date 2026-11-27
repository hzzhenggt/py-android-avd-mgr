import json
from pathlib import Path
import queue
import socket
import tempfile
import unittest
from unittest.mock import patch

import app_config
import emulator_manager as m
from tools.create_basic13 import create


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def config(self, data):
        path = self.root / 'config.json'
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def make_avd(self, home, name='Test33', external=None):
        directory = external or home / (name + '.avd')
        directory.mkdir(parents=True)
        (directory / 'config.ini').write_text(
            'hw.cpu.arch=x86_64\nhw.cpu.ncore=4\nhw.ramSize=2048\nimage.sysdir.1=system-images/android-33/default/x86_64/\n', encoding='utf-8')
        return directory

    def test_explicit_config_wins_and_paths_are_relative_to_file(self):
        config = app_config.load_settings(self.config({'sdk_root': 'sdk', 'avd_home': 'avds'}),
                                           {'ANDROID_HOME': 'elsewhere', 'ANDROID_AVD_HOME': 'other'})
        self.assertEqual(config['sdk_root'], self.root / 'sdk')
        self.assertEqual(config['avd_home'], self.root / 'avds')

    def test_android_home_precedes_legacy_sdk_root(self):
        config = app_config.load_settings(self.config({}), {'ANDROID_HOME': str(self.root / 'new'),
                                                           'ANDROID_SDK_ROOT': str(self.root / 'old')})
        self.assertEqual(config['sdk_root'], self.root / 'new')

    def test_invalid_ports_are_rejected(self):
        for ports in ({'A': 5555}, {'A': True}, {'A': '5554'}, {'A': 5554, 'B': 5554}, {'A': 9999}):
            with self.subTest(ports=ports), self.assertRaises(ValueError):
                app_config.load_settings(self.config({'ports': ports}), {})

    def test_non_boolean_quickboot_is_rejected(self):
        with self.assertRaises(ValueError):
            app_config.load_settings(self.config({'quickboot': 'false'}), {})

    def test_non_string_path_is_rejected(self):
        with self.assertRaises(ValueError):
            app_config.load_settings(self.config({'sdk_root': 123}), {})

    def test_direct_and_external_avds_are_discovered(self):
        home = self.root / 'avds'
        self.make_avd(home)
        external = self.make_avd(home, external=self.root / 'external')
        (home / 'Linked33.ini').write_text('path={}\ntarget=android-33\n'.format(external), encoding='utf-8')
        devices = m.discover(home)
        self.assertEqual(set(devices), {'Test33', 'Linked33'})
        self.assertEqual(devices['Linked33']['path'], external)
        self.assertEqual(devices['Test33']['version'], '13')

    def test_relative_avd_pointer(self):
        home = self.root / 'avd'
        directory = self.make_avd(home)
        (home / 'Pointer.ini').write_text('path.rel=avd/Test33.avd\n', encoding='utf-8')
        self.assertEqual(m.discover(home)['Pointer']['path'], directory)

    def test_missing_avd_directory_is_empty(self):
        self.assertEqual(m.discover(self.root / 'missing'), {})

    def test_fixed_port_cannot_fall_back_to_another_port(self):
        with patch.object(m, 'free_port', return_value=False), self.assertRaises(RuntimeError):
            m.allocate_port(5564, set())

    def test_auto_port_skips_adb_and_os_occupancy(self):
        with patch.object(m, 'free_port', side_effect=lambda port: port != 5556):
            self.assertEqual(m.allocate_port(None, {5554}), 5558)

    def test_os_bound_port_is_not_free(self):
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            self.assertFalse(m.free_port(occupied.getsockname()[1]))

    def test_first_boot_does_not_attempt_missing_snapshot(self):
        device = {'name': 'Fresh', 'path': self.root, 'quickboot': True}
        self.assertIn('-no-snapshot-load', m.launch_arguments(device, 5564))
        snapshot = self.root / 'snapshots/default_boot/snapshot.pb'
        snapshot.parent.mkdir(parents=True)
        snapshot.touch()
        self.assertNotIn('-no-snapshot-load', m.launch_arguments(device, 5564))
        device['quickboot'] = False
        self.assertIn('-no-snapshot', m.launch_arguments(device, 5564))

    def test_mismatched_identity_blocks_mutation(self):
        manager = m.Manager.__new__(m.Manager)
        manager.devices = {'Expected': {'arch': 'x86_64'}}
        with patch.object(m, 'run', return_value='Different\nOK') as command:
            with self.assertRaises(RuntimeError):
                manager.operate('Expected', 'stop', None, 'emulator-5564')
            self.assertEqual(command.call_count, 1)
            self.assertEqual(command.call_args.args[0][-3:], ['emu', 'avd', 'name'])

    def test_offline_port_does_not_establish_device_identity(self):
        manager = m.Manager.__new__(m.Manager)
        manager.devices = {'Expected': {}}
        manager.events = queue.Queue()
        with patch.object(m, 'PORTS', {'Expected': 5564}), patch.object(m, 'run', return_value='List of devices attached\nemulator-5564\toffline'):
            manager.poll()
        kind, (states, serials, _) = manager.events.get_nowait()
        self.assertEqual(kind, 'snapshot')
        self.assertIn('Expected', states)
        self.assertNotIn('Expected', serials)

    def image(self):
        image = self.root / 'image'
        image.mkdir()
        for filename in ('system.img', 'vendor.img', 'userdata.img', 'kernel-ranchu', 'ramdisk.img'):
            (image / filename).touch()
        (image / 'source.properties').write_text('AndroidVersion.ApiLevel=33\nSystemImage.Abi=x86_64\nSystemImage.TagId=default\n', encoding='utf-8')
        return image

    def test_create_profile_preserves_existing_data(self):
        settings = {'avd_home': self.root / 'avds', 'sdk_root': self.root / 'sdk'}
        image = self.image()
        directory = create(settings, image_dir=image)
        (directory / 'userdata-marker').write_text('keep', encoding='utf-8')
        with self.assertRaises(FileExistsError):
            create(settings, image_dir=image)
        self.assertEqual((directory / 'userdata-marker').read_text(), 'keep')
        self.assertIn('Basic_API33', m.discover(settings['avd_home']))

    def test_profile_rejects_wrong_image_and_path_like_name(self):
        settings = {'avd_home': self.root / 'avds', 'sdk_root': self.root / 'sdk'}
        image = self.image()
        with self.assertRaises(ValueError):
            create(settings, '../outside', image)
        (image / 'source.properties').write_text('AndroidVersion.ApiLevel=34\nSystemImage.Abi=arm64\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            create(settings, image_dir=image)


if __name__ == '__main__':
    unittest.main()
