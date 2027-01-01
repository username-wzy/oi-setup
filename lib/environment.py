import ctypes
import json
import os
import sqlite3
import struct
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from common import *

# ---- 可选界面 / 扩展（config.json 的 ui 段） -------------------------------
SOLVERS = {
    'cph-ng': ('langningchen', 'cph-ng'),
    'cph': ('divyanshuagrawal', 'competitive-programming-helper'),
}
ICONS = {
    'material': ('pkief', 'material-icon-theme'),
    'atom-material': ('atommaterial', 'a-file-icon-vscode'),
    'none': None,
}
LOCALES = {
    'zh-cn': ('ms-ceintl', 'vscode-language-pack-zh-hans'),
    'en': None,
}
LANGUAGE_SERVERS = {
    'clangd': ('llvm-vs-code-extensions', 'vscode-clangd'),
}
FORMAT_STYLES = {
    'webkit': 'WebKit',
    'llvm': 'LLVM',
    'google': 'Google',
    'chromium': 'Chromium',
    'mozilla': 'Mozilla',
    'gnu': 'GNU',
    'microsoft': 'Microsoft',
    'file': 'file',
}
CPP_STANDARDS = {
    'c++23': 'C++23',
    'c++20': 'C++20',
    'c++17': 'C++17',
    'c++14': 'C++14',
    'c++11': 'C++11',
}
# __cplusplus values used to prove the requested standard is really enabled.
CPP_STANDARD_MINIMUM = {'c++23': 202100, 'c++20': 202002, 'c++17': 201703, 'c++14': 201402, 'c++11': 201103}
EDITOR_FONT_WEIGHTS = {True: 'bold', False: 'normal'}
THEMES = {
    'light-modern': ('Default Light Modern', None),
    'dark-modern': ('Default Dark Modern', None),
    'light': ('Default Light+', None),
    'dark': ('Default Dark+', None),
    'after-dark': ('After Dark', ('ssmi', 'after-dark')),
    'tokyo-night': ('Tokyo Night', ('enkia', 'tokyo-night')),
    'github-light': ('GitHub Light Default', ('github', 'github-vscode-theme')),
    'github-dark': ('GitHub Dark Default', ('github', 'github-vscode-theme')),
}
FONTS = {
    'sf-mono': "'SF Mono', 'JetBrains Mono', Consolas, 'Courier New', monospace",
    'jetbrains': "'JetBrains Mono', 'SF Mono', Consolas, 'Courier New', monospace",
    'nerd-font': "'JetBrainsMono Nerd Font', 'JetBrains Mono', 'SF Mono', monospace",
}
UI_DEFAULTS = {
    'theme': 'after-dark',
    'editor_font': 'sf-mono',
    'terminal_font': 'nerd-font',
    'solver': 'cph-ng',
    'icon_theme': 'atom-material',
    'locale': 'zh-cn',
    'language_server': 'clangd',
    'format_style': 'webkit',
    'cpp_standard': 'c++23',
    'bold_font': True,
}
UI_CHOICES = {
    'theme': [('light-modern','Light Modern'),('dark-modern','Dark Modern'),('light','Light+'),('dark','Dark+'),
              ('after-dark','After Dark'),('tokyo-night','Tokyo Night'),('github-light','GitHub Light'),('github-dark','GitHub Dark')],
    'editor_font': [('sf-mono','SF Mono'),('jetbrains','JetBrains Mono'),('nerd-font','JetBrainsMono Nerd Font')],
    'terminal_font': [('sf-mono','SF Mono'),('jetbrains','JetBrains Mono'),('nerd-font','JetBrainsMono Nerd Font')],
    'solver': [('cph-ng','CPH-NG（洛谷）'),('cph','CPH（经典版）')],
    'icon_theme': [('material','Material Icon Theme'),('atom-material','Atom Material Icons'),('none','无')],
    'locale': [('zh-cn','简体中文'),('en','English')],
    'language_server': [('clangd','clangd')],
    'format_style': [('webkit','WebKit'),('llvm','LLVM'),('google','Google'),('chromium','Chromium'),
                     ('mozilla','Mozilla'),('gnu','GNU'),('microsoft','Microsoft'),('file','遵循 .clang-format')],
    'cpp_standard': [('c++23','C++23'),('c++20','C++20'),('c++17','C++17'),('c++14','C++14'),('c++11','C++11')],
    'bold_font': [(True,'开启（加粗）'),(False,'关闭（常规）')],
}
UI_TITLES = {'theme':'颜色主题','editor_font':'编辑器字体','terminal_font':'终端字体',
             'solver':'刷题插件','icon_theme':'图标主题','locale':'界面语言',
             'language_server':'C++ 语言服务器','format_style':'clang-format 默认格式',
             'cpp_standard':'C++ 语言标准','bold_font':'编辑器字体加粗'}


def ui_options(config):
    ui = config.get('ui') or {}
    tables = {'theme': THEMES, 'editor_font': FONTS, 'terminal_font': FONTS,
              'solver': SOLVERS, 'icon_theme': ICONS, 'locale': LOCALES,
              'language_server': LANGUAGE_SERVERS, 'format_style': FORMAT_STYLES,
              'cpp_standard': CPP_STANDARDS, 'bold_font': EDITOR_FONT_WEIGHTS}
    opts = {}
    for key, default in UI_DEFAULTS.items():
        value = ui.get(key)
        if value is None:
            value = default
        if key == 'bold_font':
            invalid = not isinstance(value, bool)
        else:
            invalid = not isinstance(value, str) or value not in tables[key]
        if invalid:
            raise SetupError('Unknown ui option: ' + key + '=' + str(value))
        opts[key] = value
    return opts


def compiler_args(ui):
    return '-O2 -std=' + ui['cpp_standard'] + ' -Wall'


def extensions_for(config):
    ui = ui_options(config)
    result = [('ms-vscode', 'cpptools'), ('cweijan', 'vscode-office')]
    if ui['language_server'] == 'clangd':
        pair = LANGUAGE_SERVERS['clangd']
        if pair not in result:
            result.append(pair)
    for pair in (SOLVERS[ui['solver']], ICONS[ui['icon_theme']], THEMES[ui['theme']][1], LOCALES[ui['locale']]):
        if pair and pair not in result:
            result.append(pair)
    return result


def code_command(root):
    base = root / 'vscode'
    scripts = [p for p in (base/'resources/app/out/cli.js',) if p.is_file()]
    if not scripts:
        scripts = list(base.glob('*/resources/app/out/cli.js'))
    if len(scripts) != 1:
        raise SetupError('Cannot locate the official VS Code CLI entry')
    return [base/'Code.exe', scripts[0]]


def install_software(config):
    root = root_path(config)
    require_closed(root/'vscode/Code.exe', profile=root/'code-data')
    names = ['vscode_windows', 'gcc_windows', 'clangd_windows', 'yaml_wheel', 'flclash', 'companion_edge']
    assets = resources(config, names)
    stage_extract(assets['vscode_windows'], root / 'vscode')
    stage_extract(assets['gcc_windows'], root / 'compiler', True)
    stage_extract(assets['clangd_windows'], root / 'clangd', True)
    stage_extract(assets['flclash'], root / 'flclash')
    # PyYAML's pure Python loader is sufficient; never install global packages.
    vendor = BASE / 'lib' / 'vendor'
    vendor.mkdir(exist_ok=True)
    with zipfile.ZipFile(assets['yaml_wheel']) as z:
        for name in z.namelist():
            if name.startswith('yaml/') and name.endswith('.py'):
                target = vendor / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    if str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))
    compiler_bin = root / 'compiler/bin'
    os.environ['PATH'] = str(compiler_bin) + os.pathsep + os.environ.get('PATH', '')
    update_path(root)
    return {'root': str(root), 'compiler': str(compiler_bin / 'g++.exe')}


def update_path(root):
    paths = [str(root / 'compiler/bin'), str(root / 'vscode/bin')]
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
        try:
            old, kind = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            old, kind = '', winreg.REG_EXPAND_SZ
        items = [x for x in old.split(';') if x and os.path.normcase(os.path.expandvars(x).rstrip('\\/')) not in {os.path.normcase(x) for x in paths}]
        new = ';'.join(paths + items)
        if old != new:
            state = root / 'path-before.json'
            if not state.exists():
                write_json(state, {'path': old, 'kind': kind})
            winreg.SetValueEx(key, 'Path', 0, kind, new)
    result = ctypes.c_size_t()
    ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x001a, 0, 'Environment', 2, 2000, ctypes.byref(result))


MINGW_ARCH = 'x86_64-w64-mingw32'


def clangd_include_dirs(compiler_root):
    """Bundled MinGW header search dirs (newest toolchain version only)."""
    base = Path(compiler_root)
    cxx = sorted((p for p in (base/'include'/'c++').glob('*') if p.is_dir()), reverse=True)
    gcc = sorted((p for p in (base/'lib'/'gcc'/MINGW_ARCH).glob('*') if p.is_dir()), reverse=True)
    candidates = []
    for version in cxx[:1]:
        candidates += [version, version/MINGW_ARCH, version/'backward']
    for version in gcc[:1]:
        candidates += [version/'include', version/'include-fixed']
    candidates.append(base/MINGW_ARCH/'include')
    return [str(p) for p in candidates if p.is_dir()]


def clangd_fallback_flags(ui, compiler_root):
    """Flags clangd uses for its fallback command when no compile_commands.json exists.

    The fallback command is a plain clang targeting MSVC, so --query-driver never
    fires and the bundled MinGW headers stay invisible; -isystem entries point it
    at them explicitly, and --target keeps macro/ABI semantics aligned with g++.
    """
    flags = ['-std=' + ui['cpp_standard'], '--target=' + MINGW_ARCH]
    flags += [flag for directory in clangd_include_dirs(compiler_root) for flag in ('-isystem', directory)]
    return flags


def profile_settings_for(config, profile, root):
    """Return (settings, ui) written into VS Code user settings for this config."""
    settings = json.loads(json.loads(profile['settings'])['settings'])
    ui = ui_options(config)
    compiler = str(root / 'compiler/bin/g++.exe')
    settings['C_Cpp.default.compilerPath'] = compiler
    settings['C_Cpp.default.cppStandard'] = ui['cpp_standard']
    settings['workbench.colorTheme'] = THEMES[ui['theme']][0]
    settings['editor.fontFamily'] = FONTS[ui['editor_font']]
    settings['editor.fontWeight'] = EDITOR_FONT_WEIGHTS[ui['bold_font']]
    settings['terminal.integrated.fontFamily'] = FONTS[ui['terminal_font']]
    format_style = FORMAT_STYLES[ui['format_style']]
    settings['C_Cpp.clang_format_fallbackStyle'] = format_style
    settings['C_Cpp.clang_format_style'] = format_style
    if ui['language_server'] == 'clangd':
        settings['clangd.path'] = str(root/'clangd/bin/clangd.exe')
        settings['clangd.arguments'] = ['--header-insertion=iwyu', '--query-driver=*']
        settings['clangd.fallbackFlags'] = clangd_fallback_flags(ui, root/'compiler')
        settings['clangd.format.style'] = format_style
    if ui['icon_theme'] == 'none':
        settings.pop('workbench.iconTheme', None); settings.pop('workbench.productIconTheme', None)
    elif ui['icon_theme'] == 'material':
        settings['workbench.iconTheme'] = 'material-icon-theme'; settings.pop('workbench.productIconTheme', None)
    else:
        settings['workbench.iconTheme'] = 'a-file-icon-vscode'
        settings['workbench.productIconTheme'] = 'a-file-icon-vscode-product-icon-theme'
    if ui['solver'] == 'cph-ng':
        settings = {k: v for k, v in settings.items() if not k.startswith(('cph.', 'cph-ng.'))}
        settings['cph-ng.languages.cppCompiler'] = compiler
        settings['cph-ng.languages.cppCompilerArgs'] = compiler_args(ui)
        settings['cph-ng.companion.listenPort'] = config['browser']['companion_port']
        settings['cph-ng.sidebar.showOobe'] = False
    else:
        settings = {k: v for k, v in settings.items() if not k.startswith(('cph-ng.', 'cph.language.'))}
        settings['cph.language.cpp.Command'] = compiler
        settings['cph.language.cpp.Args'] = compiler_args(ui)
    return settings, ui


def profile_keybindings_text(profile):
    """Return keybindings.json text. VS Code exports JSONC (comments allowed), so keep it verbatim."""
    value = json.loads(profile['keybindings'])['keybindings']
    if not isinstance(value, str):
        raise SetupError('Profile keybindings must be exported as JSON text')
    return value


def _same_json_file(path, expected):
    try:
        return read_json(path) == expected
    except (OSError, ValueError):
        return False


def import_profile(config):
    root = root_path(config)
    require_closed(root/'vscode/Code.exe', profile=root/'code-data')
    profile = read_json(BASE / config['profile'])
    settings, ui = profile_settings_for(config, profile, root)
    keybindings = profile_keybindings_text(profile)
    user = root / 'code-data/User'
    user.mkdir(parents=True, exist_ok=True)
    settings_path = user / 'settings.json'
    if not _same_json_file(settings_path, settings):
        backup(settings_path)
        write_json(settings_path, settings)
    keybindings_path = user / 'keybindings.json'
    keybindings_data = keybindings.encode('utf-8')
    if not (keybindings_path.is_file() and keybindings_path.read_bytes() == keybindings_data):
        backup(keybindings_path)
        keybindings_path.write_bytes(keybindings_data)
    snippets = json.loads(profile['snippets'])['snippets']
    for name, text in snippets.items():
        destination = user / 'snippets' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode('utf-8')
        if not (destination.is_file() and destination.read_bytes() == data):
            backup(destination)
            destination.write_bytes(data)
    storage = user / 'globalStorage/state.vscdb'
    storage.parent.mkdir(exist_ok=True)
    backup(storage)
    with sqlite3.connect(str(storage), timeout=3) as db:
        db.execute('CREATE TABLE IF NOT EXISTS ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)')
        columns = {row[1] for row in db.execute('PRAGMA table_info(ItemTable)')}
        if columns != {'key','value'}:
            raise SetupError('Unsupported VS Code state storage schema')
        states = json.loads(profile['globalState'])['storage']
        for k, v in states.items():
            db.execute('INSERT OR REPLACE INTO ItemTable VALUES (?,?)', (k, v))
        row = db.execute('SELECT value FROM ItemTable WHERE key=?', ('__$__targetStorageMarker',)).fetchone()
        marker = json.loads(row[0]) if row else {}
        marker.update({k: 0 for k in states})
        db.execute('INSERT OR REPLACE INTO ItemTable VALUES (?,?)', ('__$__targetStorageMarker', json.dumps(marker)))
    extension_dir = root / 'extensions'
    loaded = extensions_for(config)
    for publisher, name in loaded:
        platform = 'win32-x64' if name == 'cpptools' else 'universal'
        key = 'vsix_' + name + '_' + platform
        asset = resources(config, [key])[key]
        with zipfile.ZipFile(asset) as z:
            package = json.loads(z.read('extension/package.json'))
            if (package['publisher'] + '.' + package['name']).lower() != (publisher+'.'+name).lower():
                raise SetupError('Unexpected extension identity: ' + name)
            if name == 'cpptools':
                vsix_manifest = z.read('extension.vsixmanifest').decode('utf-8')
                if 'TargetPlatform="' + platform + '"' not in vsix_manifest:
                    raise SetupError('C/C++ VSIX is not the expected platform')
        args = code_command(root) + ['--user-data-dir', root/'code-data', '--extensions-dir', extension_dir,
                '--install-extension', asset, '--force']
        child_env = os.environ.copy()
        child_env['ELECTRON_RUN_AS_NODE'] = '1'
        child_env.pop('VSCODE_DEV', None)
        run(args, timeout=240, env=child_env)
    return {'profile': str(user), 'extensions': len(loaded),
            'cpp_standard': ui['cpp_standard'], 'bold_font': ui['bold_font'], 'ui': ui}


def font_name(data):
    count = struct.unpack('>H', data[4:6])[0]
    records = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack('>4sIII', data[12+i*16:28+i*16])
        records[tag] = (offset, length)
    if b'name' not in records:
        raise SetupError('Font has no name table')
    start, length = records[b'name']
    _, count, strings = struct.unpack('>HHH', data[start:start+6])
    candidates = []
    for i in range(count):
        platform, encoding, language, name_id, size, offset = struct.unpack('>HHHHHH', data[start+6+i*12:start+18+i*12])
        if name_id == 4 and platform in (0, 1, 3):
            raw = data[start+strings+offset:start+strings+offset+size]
            text = raw.decode('utf-16-be' if platform in (0, 3) else 'mac_roman')
            candidates.append((platform == 3 and language == 0x409, text))
    if not candidates:
        raise SetupError('Font full name missing')
    return sorted(candidates, reverse=True)[0][1]


def install_fonts(config):
    assets = resources(config, ['sfmono', 'jetbrains', 'nerdfont'])
    target = local_path('%LOCALAPPDATA%/Microsoft/Windows/Fonts')
    target.mkdir(parents=True, exist_ok=True)
    installed = []
    import winreg
    for kind, archive in assets.items():
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                # Keep complete SF Mono. For fallback fonts install the regular variants only.
                leaf = name.rsplit('/', 1)[-1]
                if not leaf.lower().endswith(('.otf', '.ttf')):
                    continue
                if kind == 'jetbrains' and leaf != 'JetBrainsMono-Regular.ttf':
                    continue
                if kind == 'nerdfont' and leaf != 'JetBrainsMonoNerdFont-Regular.ttf':
                    continue
                data = z.read(name)
                full_name = font_name(data)
                destination = target / leaf
                if not destination.exists() or destination.read_bytes() != data:
                    backup(destination)
                    destination.write_bytes(data)
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows NT\CurrentVersion\Fonts') as k:
                    winreg.SetValueEx(k, full_name + (' (OpenType)' if data[:4] == b'OTTO' else ' (TrueType)'), 0, winreg.REG_SZ, str(destination))
                ctypes.windll.gdi32.AddFontResourceExW(str(destination), 0, None)
                installed.append(full_name)
    if not any(n == 'SF Mono Regular' or n == 'SF Mono' for n in installed):
        raise SetupError('SF Mono regular face is missing')
    result = ctypes.c_size_t()
    ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x001d, 0, 0, 2, 2000, ctypes.byref(result))
    return {'default': 'SF Mono', 'faces': installed}


def verify_compiler(config):
    root = root_path(config)
    ui = ui_options(config)
    standard = ui['cpp_standard']
    minimum = CPP_STANDARD_MINIMUM[standard]
    folder = root / 'checks'
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / 'standard.cpp'
    source.write_text('#include <iostream>\n#if __cplusplus < ' + str(minimum) + 'L\n#error Selected C++ standard is not enabled\n#endif\nint main(){int x;std::cin>>x;std::cout<<x+23;}\n')
    binary = folder / 'standard.exe'
    compiler = root / 'compiler/bin/g++.exe'
    # Use a writable local temp folder, including when the ambient TEMP is locked.
    child_env = os.environ.copy()
    child_env.update({'TMP': str(folder), 'TEMP': str(folder), 'TMPDIR': str(folder)})
    run([compiler, '-std=' + standard, '-O2', source, '-o', binary], timeout=60, env=child_env)
    result = subprocess.run([str(binary)], input='19\n', capture_output=True, text=True, timeout=10)
    if result.returncode or result.stdout.strip() != '42':
        raise SetupError(standard + ' compile/run check failed')
    return {'compiler': str(compiler), 'cpp_standard': standard, 'compile_and_run': 'passed'}
