import ctypes
import json
import os
import shutil
import sqlite3
import struct
import subprocess
import tempfile
import time
from pathlib import Path
from common import *

EXTENSIONS = [('ms-vscode','cpptools'), ('langningchen','cph-ng'),
              ('ms-ceintl','vscode-language-pack-zh-hans'), ('pkief','material-icon-theme'), ('cweijan','vscode-office')]


def code_cli(root):
    return root / 'vscode' / ('bin/code.cmd' if WINDOWS else 'bin/code')


def code_command(root):
    if not WINDOWS:return [code_cli(root)]
    base=root/'vscode'
    scripts=[base/'resources/app/out/cli.js']
    scripts=[p for p in scripts if p.is_file()] or list(base.glob('*/resources/app/out/cli.js'))
    if len(scripts)!=1:raise SetupError('Cannot locate the official VS Code CLI entry')
    return [base/'Code.exe',scripts[0]]


def install_software(config):
    root = root_path(config)
    require_closed(root/'vscode'/('Code.exe' if WINDOWS else 'code'),profile=root/'code-data')
    names = ['vscode_' + PLATFORM, 'gcc_' + PLATFORM, 'yaml_wheel']
    names += ['flclash', 'companion_edge'] if WINDOWS else ['firefox_linux', 'geckodriver', 'mihomo', 'companion_firefox']
    assets = resources(config, names)
    if not WINDOWS:
        packages=sorted(local_path(config.get('linux',{}).get('local_debs','assets/linux/debs')).glob('*.deb'))
        if packages:
            plan=root/'linux-debs-plan.json'
            write_json(plan,{'action':'runtime-debs','packages':[str(p.resolve()) for p in packages]})
            result=subprocess.run(['sudo','python3',str(BASE/'lib/linux-admin.py'),str(plan)],timeout=300)
            if result.returncode:raise SetupError('Local Linux runtime packages could not be installed; no downloads attempted')
    stage_extract(assets['vscode_' + PLATFORM], root / 'vscode', not WINDOWS)
    stage_extract(assets['gcc_' + PLATFORM], root / 'compiler', True)
    if WINDOWS:
        stage_extract(assets['flclash'], root / 'flclash')
    else:
        stage_extract(assets['firefox_linux'], root / 'firefox', True)
        stage_extract(assets['geckodriver'], root / 'browser-tools')
    # PyYAML's pure Python loader is sufficient; never install global packages.
    vendor = BASE / 'lib' / 'vendor'
    vendor.mkdir(exist_ok=True)
    with zipfile.ZipFile(assets['yaml_wheel']) as z:
        for name in z.namelist():
            if name.startswith('yaml/') and name.endswith('.py'):
                target = vendor / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    sys_path = str(vendor)
    import sys
    if sys_path not in sys.path:
        sys.path.insert(0, sys_path)
    compiler_bin = root / 'compiler/bin'
    os.environ['PATH'] = str(compiler_bin) + os.pathsep + os.environ.get('PATH', '')
    if not WINDOWS:
        libs = [root / 'compiler/lib', root / 'compiler/lib64']
        os.environ['LD_LIBRARY_PATH'] = os.pathsep.join(str(p) for p in libs) + os.pathsep + os.environ.get('LD_LIBRARY_PATH','')
        # No apt upgrade and no replacement of /usr/bin/g++.
        for executable in [root / 'vscode/code', root / 'firefox/firefox', root / 'compiler/bin/g++']:
            result = subprocess.run(['ldd', str(executable)], capture_output=True, text=True)
            if 'not found' in result.stdout:
                raise SetupError('A local Linux runtime dependency is missing for ' + executable.name + '; place all required .deb packages under assets/linux/debs and resume software')
    update_path(root)
    return {'root': str(root), 'compiler': str(compiler_bin / ('g++.exe' if WINDOWS else 'g++'))}


def update_path(root):
    paths = [str(root / 'compiler/bin'), str(root / 'vscode/bin')]
    if WINDOWS:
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
    else:
        # Explicitly sourceable local environment, plus a reversible marked login block.
        import shlex
        env_file = root / 'env.sh'
        env_file.write_text('export PATH=' + shlex.quote(paths[0] + ':' + paths[1]) + ':"$PATH"\n'
                            + 'export LD_LIBRARY_PATH=' + shlex.quote(str(root / 'compiler/lib') + ':' + str(root / 'compiler/lib64')) + ':"${LD_LIBRARY_PATH:-}"\n')
        profile = Path.home() / '.profile'
        text = profile.read_text() if profile.exists() else ''
        start, end = '# BEGIN OI-SETUP', '# END OI-SETUP'
        block = start + '\n. ' + shlex.quote(str(env_file)) + '\n' + end
        import re
        new = re.sub(re.escape(start) + r'.*?' + re.escape(end), lambda _: block, text, flags=re.S) if start in text else text.rstrip() + '\n\n' + block + '\n'
        if new != text:
            backup(profile)
            profile.write_text(new)


def import_profile(config):
    root = root_path(config)
    require_closed(root/'vscode'/('Code.exe' if WINDOWS else 'code'),profile=root/'code-data')
    profile = read_json(BASE / config['profile'])
    settings = json.loads(json.loads(profile['settings'])['settings'])
    compiler = str(root / 'compiler/bin' / ('g++.exe' if WINDOWS else 'g++'))
    settings['C_Cpp.default.compilerPath'] = compiler
    settings['C_Cpp.default.cppStandard'] = 'c++23'
    settings['cph-ng.languages.cppCompiler'] = compiler
    settings['cph-ng.languages.cppCompilerArgs'] = '-O2 -std=c++23 -Wall'
    settings['cph-ng.companion.listenPort'] = config['browser']['companion_port']
    user = root / 'code-data/User'
    user.mkdir(parents=True, exist_ok=True)
    for name, content in [('settings.json', settings),
                          ('keybindings.json', json.loads(json.loads(profile['keybindings'])['keybindings']))]:
        destination = user / name
        if destination.exists() and read_json(destination) == content:
            continue
        backup(destination)
        write_json(destination, content)
    snippets = json.loads(profile['snippets'])['snippets']
    for name, text in snippets.items():
        destination = user / 'snippets' / name
        destination.parent.mkdir(exist_ok=True)
        if destination.exists() and destination.read_text(encoding='utf-8') != text:
            backup(destination)
        destination.write_text(text, encoding='utf-8')
    storage = user / 'globalStorage/state.vscdb'
    storage.parent.mkdir(exist_ok=True)
    backup(storage)
    with sqlite3.connect(str(storage), timeout=3) as db:
        db.execute('CREATE TABLE IF NOT EXISTS ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)')
        columns = {row[1] for row in db.execute('PRAGMA table_info(ItemTable)')}
        if columns != {'key','value'}:
            raise SetupError('Unsupported VS Code state storage schema')
        states = json.loads(profile['globalState'])['storage']
        for k,v in states.items():
            db.execute('INSERT OR REPLACE INTO ItemTable VALUES (?,?)', (k,v))
        row = db.execute('SELECT value FROM ItemTable WHERE key=?', ('__$__targetStorageMarker',)).fetchone()
        marker = json.loads(row[0]) if row else {}
        marker.update({k:0 for k in states})
        db.execute('INSERT OR REPLACE INTO ItemTable VALUES (?,?)', ('__$__targetStorageMarker', json.dumps(marker)))
    extension_dir = root / 'extensions'
    for publisher, name in EXTENSIONS:
        platform = ('win32-x64' if WINDOWS else 'linux-x64') if name == 'cpptools' else 'universal'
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
        args = code_command(root)+['--user-data-dir', root/'code-data', '--extensions-dir', extension_dir,
                '--install-extension', asset, '--force']
        child_env=os.environ.copy()
        if WINDOWS:
            child_env['ELECTRON_RUN_AS_NODE']='1'
            child_env.pop('VSCODE_DEV',None)
        run(args, timeout=240,env=child_env)
    return {'profile': str(user), 'extensions': 5, 'cpp_standard': 'c++23'}


def font_name(data):
    count = struct.unpack('>H', data[4:6])[0]
    records = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack('>4sIII', data[12+i*16:28+i*16])
        records[tag] = (offset,length)
    if b'name' not in records:
        raise SetupError('Font has no name table')
    start, length = records[b'name']
    _, count, strings = struct.unpack('>HHH', data[start:start+6])
    candidates = []
    for i in range(count):
        platform, encoding, language, name_id, size, offset = struct.unpack('>HHHHHH', data[start+6+i*12:start+18+i*12])
        if name_id == 4 and platform in (0,1,3):
            raw = data[start+strings+offset:start+strings+offset+size]
            text = raw.decode('utf-16-be' if platform in (0,3) else 'mac_roman')
            candidates.append((platform == 3 and language == 0x409, text))
    if not candidates:
        raise SetupError('Font full name missing')
    return sorted(candidates, reverse=True)[0][1]


def install_fonts(config):
    assets = resources(config, ['sfmono','jetbrains','nerdfont'])
    target = local_path('%LOCALAPPDATA%/Microsoft/Windows/Fonts') if WINDOWS else Path.home()/'.local/share/fonts/oi-setup'
    target.mkdir(parents=True, exist_ok=True)
    installed = []
    for kind, archive in assets.items():
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                # Keep complete SF Mono. For fallback fonts install the regular variants only.
                leaf = name.rsplit('/',1)[-1]
                if not leaf.lower().endswith(('.otf','.ttf')):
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
                if WINDOWS:
                    import winreg
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows NT\CurrentVersion\Fonts') as k:
                        winreg.SetValueEx(k, full_name + (' (OpenType)' if data[:4] == b'OTTO' else ' (TrueType)'), 0, winreg.REG_SZ, str(destination))
                    ctypes.windll.gdi32.AddFontResourceExW(str(destination), 0, None)
                installed.append(full_name)
    if not any(n == 'SF Mono Regular' or n == 'SF Mono' for n in installed):
        raise SetupError('SF Mono regular face is missing')
    if WINDOWS:
        result = ctypes.c_size_t()
        ctypes.windll.user32.SendMessageTimeoutW(0xffff, 0x001d, 0, 0, 2, 2000, ctypes.byref(result))
    else:
        run(['fc-cache','-f', str(target)])
        matched = run(['fc-match', '-f', '%{family}', 'SF Mono'])
        if 'SF Mono' not in matched:
            raise SetupError('Fontconfig did not resolve SF Mono')
    return {'default': 'SF Mono', 'faces': installed}


def verify_compiler(config):
    root = root_path(config)
    folder = root / 'checks'
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / 'cpp23.cpp'
    source.write_text('#include <iostream>\n#if __cplusplus <= 202002L\n#error C++23 required\n#endif\nint main(){int x;std::cin>>x;std::cout<<x+23;}\n')
    binary = folder / ('cpp23.exe' if WINDOWS else 'cpp23')
    compiler = root/'compiler/bin'/('g++.exe' if WINDOWS else 'g++')
    # Use a writable local temp folder, including when the ambient TEMP is locked.
    child_env = os.environ.copy()
    child_env.update({'TMP':str(folder),'TEMP':str(folder),'TMPDIR':str(folder)})
    run([compiler, '-std=c++23','-O2',source,'-o',binary], timeout=60, env=child_env)
    result = subprocess.run([str(binary)], input='19\n', capture_output=True, text=True, timeout=10)
    if result.returncode or result.stdout.strip() != '42':
        raise SetupError('C++23 compile/run check failed')
    return {'compiler': str(compiler), 'compile_and_run': 'passed'}
