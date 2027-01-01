import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))

from common import SetupError, missing_resources_from_manifest
from environment import (UI_CHOICES, compiler_args, extensions_for, profile_keybindings_text,
                         profile_settings_for, ui_options)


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

    def test_default_config_selects_cpp23_and_bold_font(self):
        config = example_config()
        options = ui_options(config)

        self.assertEqual(options['cpp_standard'], 'c++23')
        self.assertIs(options['bold_font'], True)
        self.assertEqual(compiler_args(options), '-O2 -std=c++23 -Wall')

    def test_tokyo_night_theme_selects_its_extension(self):
        config = example_config()
        config['ui']['theme'] = 'tokyo-night'

        self.assertEqual(ui_options(config)['theme'], 'tokyo-night')
        self.assertIn(('enkia', 'tokyo-night'), extensions_for(config))

    def test_bold_font_false_is_not_replaced_by_default(self):
        config = example_config()
        config['ui']['bold_font'] = False

        self.assertIs(ui_options(config)['bold_font'], False)

    def test_alternative_cpp_standards_change_compiler_args(self):
        config = example_config()
        for standard in ('c++20', 'c++17', 'c++14', 'c++11'):
            with self.subTest(standard=standard):
                config['ui']['cpp_standard'] = standard
                options = ui_options(config)
                self.assertEqual(options['cpp_standard'], standard)
                self.assertEqual(compiler_args(options), '-O2 -std=' + standard + ' -Wall')

    def test_invalid_cpp_standard_and_font_weight_are_rejected(self):
        config = example_config()
        config['ui']['cpp_standard'] = 'c++98'
        with self.assertRaises(SetupError):
            ui_options(config)

        config = example_config()
        config['ui']['bold_font'] = 'yes'
        with self.assertRaises(SetupError):
            ui_options(config)

    def test_profile_settings_follow_cpp_standard_bold_font_and_theme(self):
        config = example_config()
        config['ui'].update({
            'theme': 'tokyo-night', 'cpp_standard': 'c++17', 'bold_font': False,
            'format_style': 'google', 'solver': 'cph',
        })
        profile = json.loads((ROOT / 'profile.code-profile').read_text(encoding='utf-8-sig'))

        settings, ui = profile_settings_for(config, profile, Path('C:/OI-Setup'))

        compiler = str(Path('C:/OI-Setup/compiler/bin/g++.exe'))
        self.assertFalse(ui['bold_font'])
        self.assertEqual(settings['workbench.colorTheme'], 'Tokyo Night')
        self.assertEqual(settings['C_Cpp.default.cppStandard'], 'c++17')
        self.assertEqual(settings['editor.fontWeight'], 'normal')
        self.assertEqual(settings['clangd.fallbackFlags'], ['-std=c++17', '--target=x86_64-w64-mingw32'])
        self.assertEqual(settings['C_Cpp.clang_format_style'], 'Google')
        self.assertEqual(settings['cph.language.cpp.Command'], compiler)
        self.assertEqual(settings['cph.language.cpp.Args'], '-O2 -std=c++17 -Wall')
        self.assertNotIn('cph-ng.languages.cppCompilerArgs', settings)

    def test_profile_settings_bold_cph_ng_uses_selected_standard(self):
        config = example_config()
        config['ui'].update({'theme': 'after-dark', 'cpp_standard': 'c++20', 'bold_font': True})
        profile = json.loads((ROOT / 'profile.code-profile').read_text(encoding='utf-8-sig'))

        settings, _ = profile_settings_for(config, profile, Path('C:/OI-Setup'))

        self.assertEqual(settings['workbench.colorTheme'], 'After Dark')
        self.assertEqual(settings['C_Cpp.default.cppStandard'], 'c++20')
        self.assertEqual(settings['editor.fontWeight'], 'bold')
        self.assertEqual(settings['cph-ng.languages.cppCompilerArgs'], '-O2 -std=c++20 -Wall')
        self.assertEqual(settings['clangd.fallbackFlags'], ['-std=c++20', '--target=x86_64-w64-mingw32'])

    def test_clangd_fallback_flags_point_at_bundled_mingw_headers(self):
        config = example_config()
        config['ui']['cpp_standard'] = 'c++23'
        profile = json.loads((ROOT / 'profile.code-profile').read_text(encoding='utf-8-sig'))
        with tempfile.TemporaryDirectory() as folder:
            compiler = Path(folder) / 'compiler'
            version = compiler / 'include' / 'c++' / '16.2.0'
            arch = 'x86_64-w64-mingw32'
            (version / arch / 'bits').mkdir(parents=True)
            (version / 'backward').mkdir(parents=True)
            (compiler / 'lib' / 'gcc' / arch / '16.2.0' / 'include').mkdir(parents=True)
            (compiler / 'lib' / 'gcc' / arch / '16.2.0' / 'include-fixed').mkdir(parents=True)
            (compiler / arch / 'include').mkdir(parents=True)

            settings, _ = profile_settings_for(config, profile, Path(folder))

        expected = ['-std=c++23', '--target=x86_64-w64-mingw32', '-isystem',
                    str(version), '-isystem', str(version / 'x86_64-w64-mingw32'),
                    '-isystem', str(version / 'backward'),
                    '-isystem', str(compiler / 'lib' / 'gcc' / arch / '16.2.0' / 'include'),
                    '-isystem', str(compiler / 'lib' / 'gcc' / arch / '16.2.0' / 'include-fixed'),
                    '-isystem', str(compiler / arch / 'include')]
        self.assertEqual(settings['clangd.fallbackFlags'], expected)

    def test_profile_keybindings_keep_jsonc_comments(self):
        profile = json.loads((ROOT / 'profile.code-profile').read_text(encoding='utf-8-sig'))

        text = profile_keybindings_text(profile)

        self.assertTrue(text.lstrip().startswith('//'))
        self.assertIn('ctrl+oem_7', text)
        with self.assertRaises(ValueError):
            json.loads(text)  # JSONC has comments; it must be written verbatim, not parsed as JSON


if __name__ == '__main__':
    unittest.main()
