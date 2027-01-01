import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lib'))
sys.path.insert(0, str(ROOT))

import prepare
from common import read_json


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


if __name__ == '__main__':
    unittest.main()
