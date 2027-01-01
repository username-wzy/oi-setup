import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

from common import SetupError, missing_resources_from_manifest
from environment import UI_CHOICES, extensions_for, ui_options


ROOT = Path(__file__).resolve().parents[1]


def example_config():
    return json.loads((ROOT / 'config.example.json').read_text(encoding='utf-8'))


class ConfigOptionsTests(unittest.TestCase):
    def test_missing_resources_reported_by_manifest_key(self):
        manifest = {'resources': {
            'vscode_windows': {'path': 'assets/windows/absent-vscode.zip', 'sha256': '0'},
        }}

        missing = missing_resources_from_manifest(manifest, ['vscode_windows', 'gcc_windows'])

        self.assertEqual(missing, [
            'vscode_windows: file missing',
            'gcc_windows: not prepared',
        ])

    def test_default_config_selects_clangd_and_webkit(self):
        config = example_config()
        options = ui_options(config)

        self.assertEqual(options['language_server'], 'clangd')
        self.assertEqual(options['format_style'], 'webkit')
        self.assertIn(('llvm-vs-code-extensions', 'vscode-clangd'), extensions_for(config))

    def test_every_declared_ui_choice_is_accepted(self):
        config = example_config()
        for key, choices in UI_CHOICES.items():
            for value, _ in choices:
                with self.subTest(key=key, value=value):
                    config['ui'][key] = value
                    self.assertEqual(ui_options(config)[key], value)

    def test_unknown_language_server_is_rejected(self):
        config = example_config()
        config['ui']['language_server'] = 'unknown'

        with self.assertRaises(SetupError):
            ui_options(config)


if __name__ == '__main__':
    unittest.main()
