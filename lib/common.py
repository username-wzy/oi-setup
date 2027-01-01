"""Shared, local-first setup utilities. Windows x64, Python 3.8+, no installed dependencies."""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


class SetupError(Exception):
    pass


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(path)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def local_path(value, base=BASE):
    if not isinstance(value, str) or not value.strip() or '://' in value or any(ord(c)<32 for c in value):
        raise SetupError('Expected a non-empty local path')
    p = Path(os.path.expandvars(os.path.expanduser(value)))
    return (p if p.is_absolute() else base / p).resolve()


def root_path(config):
    value = config['root']
    if isinstance(value, dict):
        # Accept older config files that nested the path under "windows".
        value = value.get('windows')
    return local_path(value)


def backup(path):
    path = Path(path)
    if path.is_file():
        destination = path.with_name(path.name + '.before-oi-' + str(time.time_ns()))
        if path.suffix in ('.sqlite', '.vscdb'):
            with sqlite3.connect(str(path)) as source, sqlite3.connect(str(destination)) as target:
                source.backup(target)
        else:
            shutil.copy2(path, destination)
        return destination


def run(args, **kwargs):
    # Never log arguments: some child processes may contain account data.
    result = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding='utf-8', errors='replace', **kwargs)
    if result.returncode:
        # Avoid echoing process output containing a private subscription URL.
        raise SetupError('Command failed: ' + Path(str(args[0])).name + ' (exit ' + str(result.returncode) + ')')
    return result.stdout.strip()


def ps(script, parameters=()):
    return run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script] + list(parameters))


def require_closed(executable=None, profile=None, process_name=None):
    """Avoid editing settings or replacing files used by a running application."""
    name = process_name or Path(executable).name
    records = json.loads(ps(BASE/'lib/processes.ps1', ['-Name', name]) or '[]')
    if isinstance(records, dict):
        records = [records]
    for item in records:
        same_exe = executable and os.path.normcase(item.get('path') or '') == os.path.normcase(str(executable))
        same_profile = profile and str(profile).lower() in (item.get('command') or '').lower()
        if (not executable and not profile) or same_exe or same_profile:
            raise SetupError('Close ' + name + ' before changing its local installation/profile')


def request_json(url, method='GET', data=None, headers=None, timeout=20):
    req = urllib.request.Request(url, method=method,
          data=None if data is None else json.dumps(data).encode(),
          headers={'Content-Type': 'application/json', **(headers or {})})
    # Loopback control traffic must not be sent to an ambient network proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as response:
        body = response.read()
        return json.loads(body) if body else {}


def safe_extract(archive, destination, strip_root=False):
    """Reject traversal, links escaping the root, absolute paths and special entries.

    With strip_root, a single wrapping folder (shared by every entry) is removed.
    """
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    archive = Path(archive)
    if not zipfile.is_zipfile(archive):
        raise SetupError('Unsupported archive format; only ZIP is accepted')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        prefix = names[0].split('/')[0] + '/' if strip_root and names else ''
        for item in z.infolist():
            raw = item.filename.replace('\\', '/')
            if strip_root and not raw.startswith(prefix):
                raise SetupError('Archive has multiple root directories')
            name = raw[len(prefix):] if prefix else raw
            if not name:
                continue
            target = (destination / name).resolve()
            try:
                target.relative_to(destination)
            except ValueError:
                raise SetupError('Unsafe archive path')
            if re.match(r'^[a-zA-Z]:', name) or name.startswith('/'):
                raise SetupError('Unsafe archive path')
            if ((item.external_attr >> 16) & 0o170000) == 0o120000:
                raise SetupError('ZIP symlinks are unsupported')
            if item.is_dir() or raw.endswith('/'):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, target.open('wb') as dst:
                    shutil.copyfileobj(src, dst)


def resources(config, names):
    manifest = read_json(BASE / config.get('resources_manifest', 'resources.lock.json'))
    missing, result = missing_resources_from_manifest(manifest, names), {}
    for name in names:
        entry = manifest.get('resources', {}).get(name)
        if not entry:
            continue
        path = local_path(entry['path'])
        if path.is_file() and sha256(path) == entry['sha256']:
            result[name] = path
    if missing:
        raise SetupError('Local resources unavailable (no download attempted):\n' + '\n'.join(missing))
    return result


def missing_resources_from_manifest(manifest, names):
    missing = []
    for name in names:
        entry = manifest.get('resources', {}).get(name)
        if not entry:
            missing.append(name + ': not prepared')
            continue
        path = local_path(entry['path'])
        if not path.is_file():
            missing.append(name + ': file missing')
        elif sha256(path) != entry['sha256']:
            missing.append(name + ': SHA-256 mismatch')
    return missing


def lock_private(path):
    path = Path(path)
    import csv, io
    sid = next(csv.reader(io.StringIO(run(['whoami', '/user', '/fo', 'csv', '/nh']))))[1]
    rights = '(OI)(CI)F' if path.is_dir() else 'F'
    run(['icacls', str(path), '/inheritance:r', '/grant:r', '*'+sid+':'+rights, '*S-1-5-18:'+rights, '*S-1-5-32-544:'+rights], timeout=15)


def stage_extract(asset, destination, strip_root=False):
    destination = Path(destination)
    marker = destination / '.oi-asset-sha256'
    digest = sha256(asset)
    if marker.is_file() and marker.read_text() == digest:
        return
    previous = None
    if destination.exists() and any(destination.iterdir()):
        if not marker.is_file() or destination.is_symlink() or getattr(os.path, 'isjunction', lambda _: False)(destination):
            raise SetupError('Installation directory is not owned by this setup: '+str(destination))
        previous = destination.with_name(destination.name + '.before-oi-' + str(time.time_ns()))
        intended = destination.parent.resolve()
        destination.resolve().relative_to(intended)
        previous.resolve().relative_to(intended)
        destination.rename(previous)
    try:
        safe_extract(asset, destination, strip_root)
        marker.write_text(digest)
    except Exception:
        if previous:
            if destination.exists():
                failed = destination.with_name(destination.name + '.incomplete-' + str(time.time_ns()))
                failed.resolve().relative_to(destination.parent.resolve())
                destination.rename(failed)
            previous.rename(destination)
        raise
