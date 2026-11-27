import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

from app_config import load_settings, save_settings, validate_proxy
import environment_setup as s


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.settings = {'sdk_root': self.root/'sdk', 'avd_home': self.root/'avd',
                         'data_dir': self.root/'data', 'download_proxy': {'mode': 'direct', 'url': ''}}

    def tearDown(self):
        self.temp.cleanup()

    def archive(self, package='platform-tools', relative='platform-tools', files=None, prefix='platform-tools'):
        files = files or {'adb.exe': b'fixture executable, not a real SDK'}
        path = self.root / (package.replace(';', '-') + '.zip')
        with zipfile.ZipFile(path, 'w') as bundle:
            for name, content in files.items():
                bundle.writestr(prefix + '/' + name, content)
        data = path.read_bytes()
        return path, dict(package=package, relative=relative, required=list(files), revision='1.0.0',
                          url=s.REPOSITORY+path.name, size=len(data), algorithm='sha1',
                          checksum=hashlib.sha1(data).hexdigest(), licenses={'sdk-license': 'fixture terms'})

    def test_proxy_configuration_rejects_auth_and_socks(self):
        for url in ('socks5://127.0.0.1:7890', 'http://name:secret@proxy:80', 'https://proxy:8080',
                    'http://proxy:99999', 'http://proxy/path', 'http://proxy/?x=1'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_proxy({'mode': 'custom', 'url': url})

    def test_explicit_proxy_cannot_be_bypassed(self):
        request = urllib.request.Request(s.REPOSITORY + 'repository2-1.xml')
        handler = s.ExplicitProxyHandler({'https': 'http://127.0.0.1:7890'})
        with patch('urllib.request.proxy_bypass', return_value=True):
            handler.proxy_open(request, 'http://127.0.0.1:7890', 'https')
        self.assertEqual(request.host, '127.0.0.1:7890')
        self.assertEqual(request._tunnel_host, 'dl.google.com')

    def test_configuration_save_preserves_port_map(self):
        path = self.root/'config.json'
        path.write_text(json.dumps({'ports': {'Device': 5564}, 'future_option': 'keep'}))
        save_settings({'download_proxy': {'mode': 'custom', 'url': 'http://127.0.0.1:7890'}}, path)
        self.assertEqual(load_settings(path)['ports'], {'Device': 5564})
        self.assertEqual(json.loads(path.read_text())['future_option'], 'keep')
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            save_settings({'download_proxy': {'mode': 'bad'}}, path)
        self.assertEqual(path.read_bytes(), before)

    def test_only_google_https_repository_urls_are_allowed(self):
        for url in ('http://dl.google.com/android/repository/file.zip', 'https://evil.example/file.zip',
                    'https://dl.google.com/other/file.zip'):
            with self.assertRaises(ValueError):
                s.official_url(url)

    def test_repository_selects_stable_windows_archive(self):
        xml = '''<repo><license id="L">actual fixture terms</license>
        <remotePackage path="emulator"><revision><major>36</major></revision><uses-license ref="L"/>
        <channelRef ref="channel-0"/><archives>
        <archive><host-os>linux</host-os><complete><size>1</size><checksum>aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</checksum><url>linux.zip</url></complete></archive>
        <archive><host-os>windows</host-os><host-bits>64</host-bits><complete><size>2</size><checksum>bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb</checksum><url>win.zip</url></complete></archive>
        </archives></remotePackage></repo>'''
        item = s.resolve_package(ET.fromstring(xml), 'emulator', s.REPOSITORY)
        self.assertEqual(item['url'], s.REPOSITORY+'win.zip')
        self.assertEqual(item['licenses'], {'L': 'actual fixture terms'})

    def test_same_license_identifier_with_different_text_is_not_lost(self):
        plan = [{'licenses': {'L': 'version one'}}, {'licenses': {'L': 'version two'}}]
        self.assertEqual(len(s.license_texts(plan)), 2)

    def test_incomplete_existing_directory_is_not_overwritten(self):
        (self.settings['sdk_root']/'platform-tools').mkdir(parents=True)
        with self.assertRaises(FileExistsError), patch.object(s, 'fetch_metadata') as fetch:
            s.plan_deployment(self.settings, log=lambda _: None)
        fetch.assert_not_called()

    def test_cancellation_prevents_network_request(self):
        cancel = threading.Event()
        cancel.set()
        with patch.object(s, 'fetch_metadata') as fetch, self.assertRaises(s.Cancelled):
            s.plan_deployment(self.settings, log=lambda _: None, cancel=cancel)
        fetch.assert_not_called()

    def test_licenses_required_before_install(self):
        _, item = self.archive()
        with self.assertRaises(PermissionError):
            s.deploy(self.settings, [item], make_avd=False)
        self.assertFalse(self.settings['sdk_root'].exists())

    def test_corrupt_archive_is_not_extracted(self):
        archive, item = self.archive()
        archive.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            s.install_archive(archive, item, self.settings)
        self.assertFalse((self.settings['sdk_root']/'platform-tools').exists())

    def test_zip_traversal_is_rejected_without_publish(self):
        archive, item = self.archive(files={'../../escape': b'unsafe'})
        with self.assertRaises(ValueError):
            s.install_archive(archive, item, self.settings)
        self.assertFalse((self.settings['sdk_root']/'platform-tools').exists())
        self.assertFalse((self.root/'escape').exists())

    def test_verified_package_publish_and_existing_target_protection(self):
        archive, item = self.archive()
        s.install_archive(archive, item, self.settings, log=lambda _: None)
        target = self.settings['sdk_root']/'platform-tools/adb.exe'
        self.assertTrue(target.is_file())
        original = target.read_bytes()
        with self.assertRaises(FileExistsError):
            s.install_archive(archive, item, self.settings)
        self.assertEqual(target.read_bytes(), original)

    def test_download_checks_size_and_digest(self):
        archive, item = self.archive()
        data = archive.read_bytes()
        class Response(io.BytesIO):
            def geturl(self):
                return item['url']
        with patch.object(s, 'opener_for') as opener:
            opener.return_value.open.return_value = Response(data)
            result = s.download_archive(item, self.settings, log=lambda _: None)
        self.assertEqual(result.read_bytes(), data)
        with patch.object(s, 'opener_for') as opener:
            self.assertEqual(s.download_archive(item, self.settings, log=lambda _: None), result)
            opener.assert_not_called()

    def test_simulated_three_component_deployment_creates_avd(self):
        a, platform = self.archive()
        b, emulator = self.archive('emulator', 'emulator', {'emulator.exe': b'fixture'}, 'emulator')
        props = b'AndroidVersion.ApiLevel=33\nSystemImage.Abi=x86_64\nSystemImage.TagId=default\n'
        files = {name: b'fixture' for name in s.REQUIRED_IMAGE}
        files['source.properties'] = props
        c, image = self.archive(s.IMAGE_PACKAGE, 'system-images/android-33/default/x86_64', files, 'x86_64')
        archives = {platform['package']: a, emulator['package']: b, image['package']: c}
        with patch.object(s, 'download_archive', side_effect=lambda item, *_: archives[item['package']]):
            result = s.deploy(self.settings, [platform, emulator, image], True, log=lambda _: None)
        self.assertTrue(result['adb'] and result['emulator'] and result['image'])
        self.assertTrue((self.settings['avd_home']/'Basic_API33.avd/config.ini').is_file())
        self.assertEqual(len(list((self.settings['data_dir']/'install-receipts').glob('*.json'))), 3)
        with patch.object(s, 'fetch_metadata') as fetch:
            self.assertEqual(s.plan_deployment(self.settings, log=lambda _: None), [])
            fetch.assert_not_called()

    def test_manual_commands_include_explicit_proxy_and_quote_paths(self):
        self.settings['download_proxy'] = {'mode': 'custom', 'url': 'http://127.0.0.1:7890'}
        commands = s.sdkmanager_commands(self.settings)
        self.assertIn('--proxy=http', commands)
        self.assertIn('--proxy_host=127.0.0.1', commands)
        self.assertIn('--proxy_port=7890', commands)
        self.assertIn('--licenses', commands)


if __name__ == '__main__':
    unittest.main()
