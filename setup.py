"""Local Windows installation orchestrator. No implicit resource or package downloads."""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent/'lib'))
from common import *
from environment import (extensions_for, ui_options, UI_CHOICES, UI_DEFAULTS, UI_TITLES, CPP_STANDARDS,
                         install_software, import_profile, install_fonts, verify_compiler)
from browser import install_companion, login_luogu, login_vjudge, open_normal, edge_executable
import proxy


# Install components shown by the interactive selector, in execution order.
STEPS = [
    ('software', '基础软件与工具链：VS Code、GCC、FlClash、Companion 扩展'),
    ('compiler', '编译器验证：按所选 C++ 标准编译并运行测试'),
    ('profile', 'VS Code 配置与扩展（按 ui 选项安装主题/字体/插件）'),
    ('fonts', '字体：SF Mono、JetBrains Mono、Nerd Font'),
    ('browser', 'Edge 扩展：解压 Companion 到本地'),
    ('shortcuts', '桌面快捷方式与 OI Control 控制目录'),
    ('proxy', '代理配置与启动（FlClash / TUN）'),
    ('login', '洛谷网页登录（需先在 config.json 填写账号）'),
    ('vjudge-login', 'VJudge 网页登录（需先在 config.json 填写账号）'),
]
STEP_KEYS = [key for key, _ in STEPS]


def required(config):
    names = ['vscode_windows', 'gcc_windows', 'sfmono', 'jetbrains', 'nerdfont', 'yaml_wheel']
    names += ['clangd_windows']
    names += ['geo_' + name for name in ('geoip.dat', 'geosite.dat', 'country.mmdb', 'GeoLite2-ASN.mmdb', 'geoip.metadb')]
    names += ['python_windows', 'flclash', 'companion_edge']
    names += ['vsix_' + name + '_' + ('win32-x64' if name == 'cpptools' else 'universal')
              for _, name in extensions_for(config)]
    return names


def check(config):
    ui = ui_options(config)
    found = resources(config, required(config))
    profile = read_json(BASE/config['profile'])
    settings = json.loads(json.loads(profile['settings'])['settings'])
    if settings.get('C_Cpp.default.cppStandard') not in CPP_STANDARDS:
        raise SetupError('Profile must declare a supported C++ standard')
    return {'target': 'windows', 'resources_verified': len(found),
            'downloads_during_install': False, 'ui': ui}


def install_control(config):
    root = root_path(config)
    control = root/'control'
    control.mkdir(parents=True, exist_ok=True)
    for name in ('setup.py', 'config.example.json', 'resources.lock.json'):
        src = BASE/name; dest = control/name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
    profile_source = local_path(config['profile'])
    if profile_source != (control/'profile.code-profile').resolve():
        shutil.copy2(profile_source, control/'profile.code-profile')
    if (BASE/'lib').resolve() != (control/'lib').resolve():
        shutil.copytree(BASE/'lib', control/'lib', dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__'))
    source = local_path(config['proxy']['local_yaml'])
    if source.is_file():
        destination = control/'assets/proxy/config.yaml'
        destination.parent.mkdir(parents=True, exist_ok=True)
        value = proxy.source_config(config, destination.parent)
        backup(destination)
        destination.write_text(proxy.yaml_module().safe_dump(value, allow_unicode=True, sort_keys=False), encoding='utf-8')
        lock_private(destination)
    installed_config = json.loads(json.dumps(config))
    installed_config['profile'] = 'profile.code-profile'
    installed_config['proxy']['local_yaml'] = 'assets/proxy/config.yaml'
    write_json(control/'config.json', installed_config)
    lock_private(control/'config.json')
    stage_extract(resources(config, ['python_windows'])['python_windows'], root/'runtime')
    for key, entry in read_json(BASE/'resources.lock.json')['resources'].items():
        if not key.startswith('geo_'):
            continue
        source = local_path(entry['path']); target = control/entry['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        if source != target.resolve():
            shutil.copy2(source, target)
    return control


def shortcuts(config):
    root = root_path(config)
    control = install_control(config)
    python = root/'runtime/python.exe'
    code = root/'vscode/Code.exe'
    code_args = ['--user-data-dir', str(root/'code-data'), '--extensions-dir', str(root/'extensions'),
                 '--locale', ui_options(config)['locale']]
    browser = edge_executable(config)
    browser_args = ['--no-first-run', '--no-default-browser-check', '--user-data-dir=' + str(root/'edge-data'),
                    '--load-extension=' + str(root/'competitive-companion'), config['luogu']['home_url']]
    items = [('VS Code OI', code, code_args), ('Luogu', browser, browser_args)]
    for title, command in [('Proxy Start', 'proxy-start'), ('Proxy Stop', 'proxy-stop'), ('Proxy Status', 'proxy-status'),
                           ('Luogu Login', 'login'), ('VJudge Login', 'vjudge-login'), ('OI Control', 'menu')]:
        items.append((title, python, [str(control/'setup.py'), command, '--config', str(control/'config.json')]))
    plan = root/'shortcuts.json'
    write_json(plan, [{'name': name, 'target': str(exe), 'arguments': subprocess.list2cmdline(args), 'directory': str(root)}
                      for name, exe, args in items])
    ps(BASE/'lib/shortcuts.ps1', ['-Plan', str(plan)])
    return {'shortcuts': len(items), 'local_control': str(control)}


def open_code(config):
    root = root_path(config)
    args = [str(root/'vscode/Code.exe'), '--user-data-dir', str(root/'code-data'),
            '--extensions-dir', str(root/'extensions'), '--locale', ui_options(config)['locale']]
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def configure(config, path):
    import getpass
    print('提示：可先用浏览器打开 '+str(BASE/'config-builder.html')+' 选择主题和字体，再在这里确认。', flush=True)
    account = config['luogu']
    account['username'] = input('洛谷用户名（留空保留）：').strip() or account['username']
    account['uid'] = input('洛谷 UID（建议填写，用于核对账号；留空保留）：').strip() or account.get('uid', '')
    account['password'] = getpass.getpass('洛谷密码（留空保留）：') or account['password']
    account['totp_secret'] = getpass.getpass('TOTP 原始密钥或 otpauth 地址（留空保留）：') or account['totp_secret']
    vjudge = config.setdefault('vjudge', {})
    vjudge['username'] = input('VJudge 用户名（留空保留）：').strip() or vjudge.get('username', '')
    vjudge['password'] = getpass.getpass('VJudge 密码（留空保留）：') or vjudge.get('password', '')
    config['proxy']['subscription_url'] = getpass.getpass('代理订阅地址（留空保留）：') or config['proxy']['subscription_url']
    ui = config.setdefault('ui', {})
    for key in UI_CHOICES:
        current = ui.get(key)
        if current is None:
            current = UI_DEFAULTS[key]
        current_label = next((label for value, label in UI_CHOICES[key]
                              if value == current and type(value) is type(current)), str(current))
        print('\n' + UI_TITLES[key] + '（当前：' + current_label + '）')
        for i, (value, label) in enumerate(UI_CHOICES[key], 1):
            print('  %d) %s%s' % (i, label, '  ←当前' if value == current and type(value) is type(current) else ''))
        raw = input('编号（留空保留）：').strip()
        if raw.isdigit() and 1 <= int(raw) <= len(UI_CHOICES[key]):
            ui[key] = UI_CHOICES[key][int(raw) - 1][0]
        elif raw:
            raise SetupError('无效选择：' + raw)
    write_json(path, config); lock_private(path)
    return {'saved_to_local_file': True, 'ui': ui_options(config)}


def check_for_updates():
    """Query upstream versions only (no downloads).

    Returns {'updates': [...], 'specs': {...}} where specs are the resolved
    download metadata for changed resources, so a confirmed update does not
    query upstream APIs a second time (halves GitHub API quota usage).
    """
    result = subprocess.run([sys.executable, str(BASE/'prepare.py'), '--check-updates', '--with-specs'],
                            cwd=str(BASE), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    if result.returncode != 0:
        raise SetupError('update check unavailable')
    data = json.loads(result.stdout)
    return {'updates': data.get('updates', []), 'specs': data.get('specs', {}),
            'skipped': data.get('skipped', [])}


def _print_updates(updates):
    for item in updates:
        before = item.get('from') or '未安装'
        after = item.get('to') or '上游新资源'
        print('  - %-40s %s -> %s' % (item.get('key', ''), before, after))


def _print_skipped(skipped):
    for entry in skipped:
        resources = '、'.join(entry.get('resources') or []) or '未知项目'
        if entry.get('reason') == 'rate_limit':
            when = entry.get('reset_local')
            reason = 'GitHub 匿名 API 配额已用尽（60 次/小时，按出口 IP 计算）' + ('，预计 ' + when + ' 重置' if when else '')
        elif entry.get('reason') == 'network':
            reason = '网络不可达（' + str(entry.get('message') or '网络错误') + '）'
        else:
            reason = '查询失败（' + str(entry.get('message') or '未知错误') + '）'
        print('  - 未检查 %s：%s' % (resources, reason))


def run_prepare_update(specs):
    print('开始联网同步软件资源（仅下载有变化的项目）...', flush=True)
    plan = json.dumps({'specs': specs})
    code = subprocess.run([sys.executable, str(BASE/'prepare.py'), '--from-specs', '-'], input=plan,
                          cwd=str(BASE), text=True, encoding='utf-8', errors='replace').returncode
    if code != 0:
        print('部分资源更新失败；将继续尝试使用本地已有版本。', flush=True)
        return False
    print('软件资源已同步到最新。', flush=True)
    return True


def run_prepare_repair():
    print('开始联网下载缺失的本地资源（按固定清单，不查询新版本）...', flush=True)
    code = subprocess.run([sys.executable, str(BASE/'prepare.py'), '--repair'], cwd=str(BASE)).returncode
    if code != 0:
        print('部分资源下载失败；未完成的项目仍需联网修复。', flush=True)
        return False
    print('本地资源缺失项已补齐。', flush=True)
    return True


def missing_resource_details(config):
    manifest = read_json(BASE/config.get('resources_manifest', 'resources.lock.json'))
    return missing_resources_from_manifest(manifest, required(config))


def offer_missing_resources(config):
    missing = missing_resource_details(config)
    if not missing:
        return True
    print('\n检测到轻量脚本包缺少以下本地资源：')
    for detail in missing:
        print('  - ' + detail)
    answer = input('是否联网按固定清单下载缺失资源？[y/N]：').strip().lower()
    if answer not in ('y', 'yes', '是'):
        print('已跳过资源下载，安装时仍会拒绝使用缺失资源。', flush=True)
        return False
    if not run_prepare_repair():
        return False
    remaining = missing_resource_details(config)
    if remaining:
        print('仍有资源未补齐：')
        for detail in remaining:
            print('  - ' + detail)
        return False
    return True


def offer_update():
    """Online check; only prompt when newer versions exist. Failure/no update means no download."""
    print('\n正在检查软件更新（仅查询版本，不下载）...', flush=True)
    try:
        plan = check_for_updates()
    except Exception:
        print('无法检查更新（可能离线或上游不可达），继续使用本地版本。', flush=True)
        return False
    updates = plan['updates']
    skipped = plan.get('skipped') or []
    if skipped:
        print('以下项目本次未能检查：')
        _print_skipped(skipped)
    if not updates:
        if skipped:
            print('已检查的项目均为最新；未检查的项目继续使用本地版本，可稍后重试。', flush=True)
        else:
            print('本地软件资源已是最新版本。', flush=True)
        return False
    print('发现可更新的软件资源：')
    _print_updates(updates)
    answer = input('是否联网同步更新以上项目？[y/N]：').strip().lower()
    if answer not in ('y', 'yes', '是'):
        print('已跳过更新，继续使用本地版本。', flush=True)
        return False
    return run_prepare_update(plan['specs'])


def update_command(config):
    """Explicit update command from an unpacked package (never runs from installed control copy)."""
    if not (BASE/'prepare.py').is_file():
        raise SetupError('Update needs the unpacked package; run setup-windows.ps1 -Action update there')
    missing = missing_resource_details(config)
    if missing:
        print('\n检测到缺失的本地资源：')
        for detail in missing:
            print('  - ' + detail)
        answer = input('是否联网按固定清单下载缺失资源？[y/N]：').strip().lower()
        if answer not in ('y', 'yes', '是'):
            return {'updated': False, 'missing': missing}
        if not run_prepare_repair():
            raise SetupError('Missing resources could not be repaired; inspect the messages above')
        missing = missing_resource_details(config)
        if missing:
            raise SetupError('Missing resources remain after repair:\n' + '\n'.join(missing))
        print('缺失资源已补齐。')
    try:
        plan = check_for_updates()
    except Exception:
        raise SetupError('Update check failed (offline or upstream unavailable); nothing downloaded')
    updates = plan['updates']
    skipped = plan.get('skipped') or []
    if skipped:
        print('以下项目本次未能检查：')
        _print_skipped(skipped)
    if not updates:
        if skipped:
            print('已检查的项目均为最新；未检查的项目继续使用本地版本，可稍后重试。')
            return {'up_to_date': False, 'updates': [], 'skipped': skipped}
        return {'up_to_date': True, 'updates': [], 'skipped': []}
    print('发现可更新的软件资源：')
    _print_updates(updates)
    answer = input('是否联网同步更新以上项目？[y/N]：').strip().lower()
    if answer not in ('y', 'yes', '是'):
        return {'updated': False, 'updates': updates, 'skipped': skipped}
    if not run_prepare_update(plan['specs']):
        raise SetupError('Resource update did not complete; inspect the messages above')
    return {'updated': True, 'updates': updates, 'skipped': skipped}


def select_steps():
    print('\n请选择要安装的组件（顺序执行）：')
    for index, (key, label) in enumerate(STEPS, 1):
        print('  %d) %-9s %s' % (index, key, label))
    raw = input('输入编号，逗号分隔（如 1,3,5；直接回车 = 全部安装；输入 0 或 n = 取消）：').strip().lower()
    if raw in ('0', 'n', 'none', 'q'):
        return []
    if not raw:
        return list(STEP_KEYS)
    chosen = set()
    for token in raw.replace('，', ',').split(','):
        token = token.strip()
        if not token:
            continue
        if not token.isdigit() or not 1 <= int(token) <= len(STEPS):
            raise SetupError('无效的组件编号：' + token)
        chosen.add(STEP_KEYS[int(token) - 1])
    return [key for key in STEP_KEYS if key in chosen]


def menu(config):
    options = {'1': proxy.start, '2': proxy.stop, '3': proxy.status, '4': login_luogu,
               '5': open_code, '6': open_normal, '7': proxy.refresh, '9': login_vjudge}
    lines = ['1 启动代理 / TUN', '2 停止代理', '3 检查代理状态', '4 洛谷登录',
             '5 打开 VS Code OI', '6 打开洛谷', '7 联网刷新订阅', '9 VJudge 登录']
    if (BASE/'prepare.py').is_file():
        options['8'] = update_command
        lines.append('8 检查并更新软件资源（联网）')
    lines.append('0 退出')
    print('\n'.join(lines))
    key = input('请选择：').strip()
    return options[key](config) if key in options else {'closed': True}


def main():
    parser = argparse.ArgumentParser(description='OI 本地环境安装与控制（Windows x64）')
    parser.add_argument('command', nargs='?', default='install',
                        choices=['install', 'resume', 'update', 'check', 'configure', 'login', 'vjudge-login', 'browser-open',
                                 'code-open', 'proxy-start', 'proxy-stop', 'proxy-status', 'refresh', 'menu'])
    parser.add_argument('--config', default=str(BASE/'config.json'))
    parser.add_argument('--steps', help='software,profile,fonts,browser,compiler,shortcuts,proxy,login,vjudge-login（跳过交互选择与更新询问）')
    args = parser.parse_args()
    if os.name != 'nt':
        raise SetupError('This package supports Windows x64 only')
    config_path = Path(args.config).resolve()
    if not config_path.exists():
        shutil.copy2(BASE/'config.example.json', config_path)
    config = read_json(config_path)
    lock_private(config_path)
    if args.command == 'check':
        print(json.dumps(check(config), ensure_ascii=False, indent=2)); return 0
    if platform.machine().lower() not in ('amd64', 'x86_64'):
        raise SetupError('This package targets x64 Windows')
    root = root_path(config)
    os.environ['PATH'] = str(root/'compiler/bin') + os.pathsep + os.environ.get('PATH', '')
    commands = {'configure': lambda: configure(config, config_path), 'login': lambda: login_luogu(config),
                'vjudge-login': lambda: login_vjudge(config),
                'browser-open': lambda: open_normal(config), 'code-open': lambda: open_code(config),
                'proxy-start': lambda: proxy.start(config), 'proxy-stop': lambda: proxy.stop(config),
                'proxy-status': lambda: proxy.status(config), 'refresh': lambda: proxy.refresh(config),
                'menu': lambda: menu(config), 'update': lambda: update_command(config)}
    if args.command in commands:
        result = commands[args.command]()
        print(json.dumps(result or {'done': True}, ensure_ascii=False, indent=2)); return 0
    tasks = {'software': install_software, 'profile': import_profile, 'fonts': install_fonts,
             'browser': install_companion, 'compiler': verify_compiler, 'shortcuts': shortcuts,
             'proxy': proxy.start, 'login': login_luogu, 'vjudge-login': login_vjudge}
    report_path = root/'setup-report.json'
    report = read_json(report_path) if report_path.exists() else {'steps': {}}
    if args.steps:
        selected = [x.strip() for x in args.steps.split(',') if x.strip()]
    elif args.command == 'resume':
        if report.get('steps'):
            selected = [k for k in tasks if report['steps'].get(k, {}).get('status') != 'passed']
        else:
            selected = list(tasks)
        if not selected:
            print('没有需要重试的步骤。'); return 0
    else:
        selected = select_steps()
        if not selected:
            print('已取消，未安装任何组件。'); return 0
    if any(k not in tasks for k in selected):
        raise SetupError('Unknown install step')
    if args.command == 'install' and not args.steps:
        if not offer_missing_resources(config):
            missing = missing_resource_details(config)
            if missing:
                raise SetupError('Required local resources remain unavailable:\n' + '\n'.join(missing))
        offer_update()
    print('检查本地安装资源；不会隐式下载缺失项。', flush=True)
    check(config)
    for name in selected:
        print('执行：' + name, flush=True)
        try:
            result = tasks[name](config)
            report['steps'][name] = {'status': 'passed', 'result': result}
            print('完成：' + name, flush=True)
        except Exception as exc:
            # Only SetupError strings are designed to be free of private URLs/keys.
            detail = str(exc) if isinstance(exc, SetupError) else type(exc).__name__ + '; inspect local environment and retry this step'
            report['steps'][name] = {'status': 'needs_attention', 'detail': detail}
            print('需要处理：' + name + ' - ' + detail, flush=True)
        report['updated_at_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        write_json(report_path, report)
    return 0 if all(report['steps'].get(name, {}).get('status') == 'passed' for name in selected) else 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (SetupError, OSError, ValueError) as exc:
        print('失败：' + (str(exc) if isinstance(exc, SetupError) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)
