import contextlib
import email.message
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
sys.path.insert(0, str(ROOT))

import prepare
from common import read_json


class FakeResponse:
    def __init__(self, body, headers):
        self._body = body
        self.headers = email.message.Message()
        for key, value in headers.items():
            self.headers[key] = value

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class PrepareRepairTests(unittest.TestCase):
    def test_repair_uses_pinned_metadata_without_upstream_queries(self):
        lock = read_json(ROOT / 'resources.lock.json')
        lock['resources'].pop('clangd_windows', None)
        lock['resources'].pop('vsix_vscode-clangd_universal', None)

        with patch.object(prepare, '_spec_clangd', side_effect=AssertionError('unexpected GitHub API query')), \
                patch.object(prepare, 'gallery', side_effect=AssertionError('unexpected Marketplace query')):
            specs = prepare.repair_specs(lock)

        clangd = specs['clangd_windows']
        self.assertEqual(clangd['version'], '23.1.0')
        self.assertEqual(clangd['upstream_sha256'], '23412a240756a162e7b98a282f36aa2a23a88db5ce16a0cbc4fef7253768c810')
        self.assertEqual(clangd['url'], 'https://github.com/clangd/clangd/releases/download/23.1.0/clangd-windows-23.1.0.zip')
        extension = specs['vsix_vscode-clangd_universal']
        self.assertIn('/publishers/llvm-vs-code-extensions/vsextensions/vscode-clangd/latest/vspackage', extension['url'])

    def test_clangd_version_check_uses_official_clangd_release(self):
        release = {
            'tag_name': '23.1.0',
            'assets': [{
                'name': 'clangd-windows-23.1.0.zip',
                'browser_download_url': 'https://example.invalid/clangd-windows-23.1.0.zip',
                'digest': 'sha256:abc123',
            }],
        }
        with patch.object(prepare, 'release', return_value=release) as release_call:
            specs = prepare._spec_clangd()

        release_call.assert_called_once_with('clangd/clangd')
        self.assertEqual(specs[0][1]['upstream_sha256'], 'abc123')

    def test_update_plan_contains_only_changed_specs(self):
        specs = {
            'vscode_windows': {'path': 'assets/windows/vscode.zip', 'url': 'https://example.invalid/v.zip', 'version': '2'},
            'gcc_windows': {'path': 'assets/windows/winlibs.zip', 'url': 'https://example.invalid/g.zip', 'version': '1'},
        }
        updates = [{'key': 'vscode_windows', 'from': '1', 'to': '2', 'reason': 'version'}]

        self.assertEqual(prepare.update_plan(specs, updates), {'vscode_windows': specs['vscode_windows']})

    def test_check_updates_with_specs_returns_download_plan(self):
        fake = {'vscode_windows': {'path': 'assets/windows/vscode.zip', 'url': 'https://example.invalid/v.zip',
                                   'upstream_sha256': 'a' * 64, 'version': '9.9.9'}}
        out = io.StringIO()
        with patch.object(prepare, 'vscode_spec', return_value=fake), \
                patch.object(prepare, 'specifications_partial', return_value=(fake, [])), \
                patch.object(sys, 'argv', ['prepare.py', '--check-updates', '--with-specs']), \
                contextlib.redirect_stdout(out):
            prepare.main()

        data = json.loads(out.getvalue())
        self.assertEqual([item['key'] for item in data['updates']], ['vscode_windows'])
        self.assertEqual(data['specs'], fake)
        self.assertEqual(data['skipped'], [])

    def test_conditional_request_reuses_cached_body_on_304(self):
        prepare.reset_etag_cache()
        url = 'https://api.github.com/repos/clangd/clangd/releases/latest'
        body = b'{"tag_name":"23.1.0"}'
        sent = []

        def respond(request, timeout=None):
            sent.append({k.lower(): v for k, v in request.header_items()})
            if len(sent) == 1:
                return FakeResponse(body, {'ETag': '"v1"', 'Content-Type': 'application/json'})
            raise urllib.error.HTTPError(url, 304, 'Not Modified', email.message.Message(), None)

        try:
            with tempfile.TemporaryDirectory() as folder, \
                    patch.object(prepare, 'BASE', Path(folder)), \
                    patch.object(prepare.urllib.request, 'urlopen', side_effect=respond):
                first = prepare.fetch(url)
                second = prepare.fetch(url)
                cached = read_json(Path(folder) / '.cache' / 'upstream-etags.json')
        finally:
            prepare.reset_etag_cache()

        self.assertEqual(first, body)
        self.assertEqual(second, body)
        self.assertNotIn('if-none-match', sent[0])
        self.assertEqual(sent[1]['if-none-match'], '"v1"')
        self.assertEqual(cached[url]['etag'], '"v1"')

    def test_rate_limit_response_is_recognized(self):
        headers = email.message.Message()
        headers['x-ratelimit-remaining'] = '0'
        headers['x-ratelimit-reset'] = '1798806162'
        limited = urllib.error.HTTPError('https://api.github.com/x', 403, 'rate limit exceeded', headers, None)
        other = urllib.error.HTTPError('https://api.github.com/x', 403, 'forbidden', email.message.Message(), None)

        self.assertIsInstance(prepare._rate_limited(limited), prepare.RateLimited)
        self.assertEqual(prepare._rate_limited(limited).reset_epoch, 1798806162)
        self.assertIsNone(prepare._rate_limited(other))

    def test_rate_limited_upstream_is_skipped_instead_of_aborting(self):
        def limited():
            raise prepare.RateLimited(1798806162)

        def working():
            return [('vscode_windows', {'path': 'assets/windows/vscode.zip',
                                        'url': 'https://example.invalid/v.zip', 'version': '2'})]

        with patch.object(prepare, 'spec_jobs', return_value=[(('gcc_windows',), limited),
                                                              (('vscode_windows',), working)]):
            specs, skipped = prepare.specifications_partial()

        self.assertEqual(sorted(specs), ['vscode_windows'])
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]['reason'], 'rate_limit')
        self.assertEqual(skipped[0]['resources'], ['gcc_windows'])
        self.assertIn('reset_local', skipped[0])
        self.assertTrue(skipped[0]['message'].startswith('GitHub API rate limit exceeded'))

    def test_check_updates_reports_skipped_resources(self):
        fake = {'vscode_windows': {'path': 'assets/windows/vscode.zip', 'url': 'https://example.invalid/v.zip',
                                   'upstream_sha256': 'a' * 64, 'version': '9.9.9'}}
        skipped = [{'resources': ['gcc_windows'], 'reason': 'rate_limit',
                    'message': 'GitHub API rate limit exceeded', 'reset_local': '20:22'}]
        out = io.StringIO()
        with patch.object(prepare, 'vscode_spec', return_value=fake), \
                patch.object(prepare, 'specifications_partial', return_value=(fake, skipped)), \
                patch.object(sys, 'argv', ['prepare.py', '--check-updates', '--with-specs']), \
                contextlib.redirect_stdout(out):
            prepare.main()

        data = json.loads(out.getvalue())
        self.assertEqual(data['skipped'], skipped)
        self.assertEqual([item['key'] for item in data['updates']], ['vscode_windows'])

    def test_from_specs_downloads_plan_from_stdin_without_upstream_queries(self):
        lock = read_json(ROOT / 'resources.lock.json')
        spec = dict(lock['resources']['vscode_windows'])
        plan = json.dumps({'specs': {'vscode_windows': spec}})
        downloaded = []

        def fake_download(key, entry):
            downloaded.append(key)
            return key, {**entry, 'bytes': 1}

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'resources.lock.json').write_text(json.dumps(lock), encoding='utf-8')
            out = io.StringIO()
            with patch.object(prepare, 'BASE', Path(folder)), \
                    patch.object(prepare, 'download', side_effect=fake_download), \
                    patch.object(prepare, 'specifications', side_effect=AssertionError('unexpected upstream query')), \
                    patch.object(sys, 'stdin', io.StringIO(plan)), \
                    patch.object(sys, 'argv', ['prepare.py', '--from-specs', '-']), \
                    contextlib.redirect_stdout(out):
                prepare.main()
            updated = read_json(Path(folder) / 'resources.lock.json')

        self.assertEqual(downloaded, ['vscode_windows'])
        self.assertEqual(updated['resources']['vscode_windows']['bytes'], 1)
        self.assertIn('Offline resources ready: 1', out.getvalue())


if __name__ == '__main__':
    unittest.main()
