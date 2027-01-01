"""Build the Windows release archives from this checkout.

Usage:
    python package.py                       # both archives -> ./dist
    python package.py --output DIR
    python package.py --offline-only
    python package.py --scripts-only

Outputs (in the output directory):
    oi-setup-offline.zip    installer + docs + assets/ (all locked resources)
    oi-setup-scripts.zip    installer + docs only, no binary resources
    SHA256SUMS.txt          SHA-256 of the archives present in that directory

Archives are reproducible: entries are sorted, timestamps and permissions are
fixed, and assets are stored without recompression, so rebuilding from the same
files yields identical bytes. Nothing is written until every pre-check passes,
and a failed build never replaces an existing archive.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT_PREFIX = 'oi-setup/'
ZIP_DATE = (2026, 1, 1, 0, 0, 0)
OFFLINE_NAME = 'oi-setup-offline.zip'
SCRIPTS_NAME = 'oi-setup-scripts.zip'

# Installer files that must exist at the top level of the package.
ROOT_FILES = ('README.md', 'QA.md', 'config-builder.html', 'config.example.json',
              'install-windows.cmd', 'setup-windows.ps1', 'setup.py', 'prepare.py',
              'profile.code-profile', 'resources.lock.json')

# Local state, credentials and dev-only files: never packed, even if present.
EXCLUDED_DIRS = {'.git', '.github', '.workbuddy', '.vscode', '.idea', 'tests', 'dist',
                 '__pycache__', '.runtime', '.cache', 'control', 'providers', 'node_modules'}
EXCLUDED_NAMES = {'config.json', 'setup-report.json', 'path-before.json', 'shortcuts.json',
                  'admin-plan.json', 'linux-debs-plan.json',
                  'package.py', '.gitignore', '.gitattributes'}
EXCLUDED_RELPATHS = {'assets/proxy/config.yaml'}
EXCLUDED_SUFFIXES = ('.pyc', '.pyo', '.download', '.rebuild', '.tmp')
CREDENTIAL_FIELDS = {'luogu': ('username', 'uid', 'password', 'totp_secret'),
                     'vjudge': ('username', 'password')}


class PackageError(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def credential_fields(config):
    """Return dotted names of credential fields that are not empty."""
    leaks = []
    if not isinstance(config, dict):
        return ['<invalid config>']
    for section, keys in CREDENTIAL_FIELDS.items():
        block = config.get(section) or {}
        for key in keys:
            if str(block.get(key) or '').strip():
                leaks.append(section + '.' + key)
    proxy = config.get('proxy') or {}
    if str(proxy.get('subscription_url') or '').strip():
        leaks.append('proxy.subscription_url')
    return leaks


def verify_resources():
    manifest = BASE / 'resources.lock.json'
    lock = json.loads(manifest.read_text(encoding='utf-8-sig'))['resources']
    problems = []
    for key in sorted(lock):
        entry = lock[key]
        path = BASE / entry['path']
        if not path.is_file():
            problems.append('%s: 缺少 %s' % (key, entry['path']))
            continue
        if 'bytes' in entry and path.stat().st_size != entry['bytes']:
            problems.append('%s: 大小不符（%d != %d）' % (key, path.stat().st_size, entry['bytes']))
        elif sha256_file(path) != entry['sha256']:
            problems.append('%s: SHA-256 不匹配（%s）' % (key, entry['path']))
    if problems:
        raise PackageError('本地资源校验失败，先执行 python prepare.py --repair 补齐：\n  '
                           + '\n  '.join(problems))
    return lock


def is_excluded(rel, name):
    if name in EXCLUDED_NAMES or name in EXCLUDED_DIRS:
        return True
    if name.endswith(EXCLUDED_SUFFIXES) or '.before-oi-' in name:
        return True
    if rel in EXCLUDED_RELPATHS or rel.startswith('assets/proxy/providers/'):
        return True
    if name.lower().endswith(('.zip', '.7z')) and not rel.startswith('assets/'):
        return True
    return False


def collect_files(output_dir):
    output_dir = Path(output_dir).resolve()
    files = []
    for dirpath, dirnames, filenames in os.walk(BASE):
        current = Path(dirpath)
        kept = []
        for name in sorted(dirnames):
            full = (current / name).resolve()
            if name in EXCLUDED_DIRS:
                continue
            # Skip the output directory itself when it lives inside the project.
            if full == output_dir or output_dir in full.parents:
                continue
            kept.append(name)
        dirnames[:] = kept
        for name in sorted(filenames):
            path = current / name
            if path.is_symlink():
                continue
            rel = path.relative_to(BASE).as_posix()
            if is_excluded(rel, name):
                continue
            files.append(rel)
    return sorted(files)


def split_packages(files):
    offline = list(files)
    scripts = [rel for rel in files
               if not rel.startswith('assets/') or rel == 'assets/proxy/README.md']
    return offline, scripts


def check_layout(offline_files, lock):
    present = set(offline_files)
    missing = [name for name in ROOT_FILES if name not in present]
    if missing:
        raise PackageError('缺少必需的安装器文件: ' + ', '.join(missing))
    missing = []
    for key in sorted(lock):
        rel = lock[key]['path'].replace('\\', '/')
        if rel not in present:
            missing.append('%s (%s)' % (key, rel))
    if missing:
        raise PackageError('资源文件未进入打包清单: ' + ', '.join(missing))
    template = json.loads((BASE / 'config.example.json').read_text(encoding='utf-8-sig'))
    leaks = credential_fields(template)
    if leaks:
        raise PackageError('config.example.json 的凭据字段必须为空: ' + ', '.join(leaks))
    extra_top = [rel for rel in offline_files if '/' not in rel and rel not in ROOT_FILES]
    return {'extra_top': extra_top}


def verify_python_sources(files):
    count = 0
    for rel in files:
        if rel.endswith('.py'):
            try:
                compile((BASE / rel).read_text(encoding='utf-8'), rel, 'exec')
            except SyntaxError as exc:
                raise PackageError('Python 语法错误: %s 第 %s 行: %s' % (rel, exc.lineno, exc.msg))
            count += 1
    return count


def verify_builder_js():
    """Check the inline script of config-builder.html; skipped without Node.js."""
    node = shutil.which('node')
    if not node:
        return False
    html = (BASE / 'config-builder.html').read_text(encoding='utf-8')
    match = re.search(r'<script>(.*?)</script>', html, re.S)
    if not match:
        raise PackageError('config-builder.html 中未找到内联脚本')
    with tempfile.TemporaryDirectory(prefix='oi-js-') as folder:
        script = Path(folder) / 'config-builder.js'
        script.write_text(match.group(1), encoding='utf-8')
        result = subprocess.run([node, '--check', str(script)], capture_output=True,
                                text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        raise PackageError('config-builder.html 脚本语法错误: ' + (result.stderr or '').strip()[:300])
    return True


def build_archive(output_dir, name, rel_files, lock):
    destination = output_dir / name
    temp = destination.with_name(destination.name + '.tmp')
    started = time.time()
    try:
        with zipfile.ZipFile(temp, 'w', allowZip64=True) as archive:
            for rel in rel_files:
                source = BASE / rel
                info = zipfile.ZipInfo(ROOT_PREFIX + rel, date_time=ZIP_DATE)
                # Assets are archives themselves: storing them avoids wasted CPU.
                info.compress_type = zipfile.ZIP_STORED if rel.startswith('assets/') else zipfile.ZIP_DEFLATED
                info.create_system = 0
                info.external_attr = 0o644 << 16
                force_zip64 = source.stat().st_size >= 0x7FFFFFFF
                with source.open('rb') as src, archive.open(info, 'w', force_zip64=force_zip64) as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
        os.replace(temp, destination)
    except BaseException:
        if temp.exists():
            temp.unlink()
        raise
    return {'name': name, 'path': destination, 'entries': len(rel_files),
            'bytes': destination.stat().st_size, 'sha256': sha256_file(destination),
            'seconds': time.time() - started}


def verify_archive(path, expected_files, lock=None):
    """Re-open the finished archive and enforce every packaging guarantee."""
    expected = {ROOT_PREFIX + rel for rel in expected_files}
    problems = []
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            problems.append('存在重复条目')
        missing = sorted(expected - set(names))
        extra = sorted(set(names) - expected)
        if missing:
            problems.append('缺少条目: ' + ', '.join(missing[:5]))
        if extra:
            problems.append('多余条目: ' + ', '.join(extra[:5]))
        for name in names:
            low = name.lower()
            forbidden = (low.endswith('/config.json') or low.endswith('/config.yaml')
                         or '/providers/' in low or '/.git/' in low or '/.github/' in low
                         or '__pycache__' in low or low.endswith('.pyc') or low.endswith('.tmp')
                         or '/control/' in low or '/.runtime/' in low or '/tests/' in low
                         or 'setup-report.json' in low or '.before-oi-' in low
                         or low.endswith('/package.py') or low.endswith('/.gitignore')
                         or low.endswith('/.gitattributes'))
            if forbidden:
                problems.append('禁止入库的条目: ' + name)
            if low.endswith(('.zip', '.7z')) and not name.startswith(ROOT_PREFIX + 'assets/'):
                problems.append('意外的压缩包条目: ' + name)
        if ROOT_PREFIX + 'config.json' in names:
            problems.append('包内含 config.json')
        if ROOT_PREFIX + 'config.example.json' not in names:
            problems.append('缺少 config.example.json')
        else:
            template = json.loads(archive.read(ROOT_PREFIX + 'config.example.json').decode('utf-8-sig'))
            leaks = credential_fields(template)
            if leaks:
                problems.append('包内模板含凭据字段: ' + ', '.join(leaks))
        if lock is not None:
            for key in sorted(lock):
                rel = lock[key]['path'].replace('\\', '/')
                arcname = ROOT_PREFIX + rel
                try:
                    info = archive.getinfo(arcname)
                except KeyError:
                    problems.append('缺少资源: ' + rel)
                    continue
                if info.file_size != (BASE / rel).stat().st_size:
                    problems.append('资源大小不符: ' + rel)
        bad = archive.testzip()
        if bad is not None:
            problems.append('CRC 校验失败: ' + bad)
    if problems:
        raise PackageError(path.name + ' 校验失败:\n  ' + '\n  '.join(problems))


def write_checksums(output_dir):
    archives = [name for name in (OFFLINE_NAME, SCRIPTS_NAME) if (output_dir / name).is_file()]
    lines = ['%s  %s' % (sha256_file(output_dir / name), name) for name in archives]
    (output_dir / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return lines


def parse_args(argv):
    parser = argparse.ArgumentParser(description='打包 Windows 发布压缩包（离线完整包 / 轻量脚本包）')
    parser.add_argument('--output', help='输出目录（默认：%s）' % (BASE / 'dist'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--offline-only', action='store_true', help='只生成 ' + OFFLINE_NAME)
    mode.add_argument('--scripts-only', action='store_true', help='只生成 ' + SCRIPTS_NAME)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    output = Path(args.output).expanduser().resolve() if args.output else (BASE / 'dist').resolve()
    started = time.time()

    print('[1/5] 校验本地资源（resources.lock.json）')
    lock = verify_resources()
    print('      %d 项资源存在且 SHA-256 一致' % len(lock))

    print('[2/5] 收集并检查文件')
    files = collect_files(output)
    offline_files, scripts_files = split_packages(files)
    layout = check_layout(offline_files, lock)
    if layout['extra_top']:
        print('      注意：以下额外顶层文件也会被打包：' + ', '.join(layout['extra_top']))
    print('      Python 语法检查通过（%d 个模块）' % verify_python_sources(files))
    if 'config-builder.html' in offline_files:
        if verify_builder_js():
            print('      config-builder.html 内联脚本语法检查通过（node --check）')
    print('      完整包 %d 个文件；轻量包 %d 个文件（含 assets/proxy/README.md）'
          % (len(offline_files), len(scripts_files)))

    print('[3/5] 写入压缩包 -> %s' % output)
    output.mkdir(parents=True, exist_ok=True)
    built = []
    if not args.scripts_only:
        built.append(build_archive(output, OFFLINE_NAME, offline_files, lock))
    if not args.offline_only:
        built.append(build_archive(output, SCRIPTS_NAME, scripts_files, None))

    print('[4/5] 校验压缩包')
    for item in built:
        is_offline = item['name'] == OFFLINE_NAME
        verify_archive(item['path'], offline_files if is_offline else scripts_files,
                       lock if is_offline else None)
        print('      %s：CRC、条目清单、无凭据检查通过' % item['name'])

    print('[5/5] 写入 SHA256SUMS.txt')
    lines = write_checksums(output)
    for line in lines:
        print('      ' + line)
    print('完成，用时 %.1f 秒。输出目录：%s' % (time.time() - started, output))
    for item in built:
        print('  %-22s %3d 个条目  %15s 字节  %s'
              % (item['name'], item['entries'], format(item['bytes'], ','),
                 item['sha256']))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except PackageError as exc:
        print('失败：' + str(exc), file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, KeyError) as exc:
        print('失败：%s: %s' % (type(exc).__name__, exc), file=sys.stderr)
        sys.exit(1)
