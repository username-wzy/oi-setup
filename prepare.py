"""Explicit online preparation/update for the Windows package. setup.py never downloads implicitly."""
import argparse
import concurrent.futures
import functools
import gzip
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
from common import BASE, SetupError, sha256, write_json, read_json

HEADERS = {'User-Agent': 'OI-Local-Setup/2.0'}
TIMEOUT = 60
GEO_FILES = ('geoip.dat', 'geosite.dat', 'country.mmdb', 'GeoLite2-ASN.mmdb', 'geoip.metadb')
VSIX_EXTENSIONS = [
    ('ms-vscode', 'cpptools'),
    ('llvm-vs-code-extensions', 'vscode-clangd'),
    ('langningchen', 'cph-ng'),
    ('divyanshuagrawal', 'competitive-programming-helper'),
    ('ms-ceintl', 'vscode-language-pack-zh-hans'),
    ('pkief', 'material-icon-theme'),
    ('atommaterial', 'a-file-icon-vscode'),
    ('ssmi', 'after-dark'),
    ('enkia', 'tokyo-night'),
    ('github', 'github-vscode-theme'),
    ('cweijan', 'vscode-office'),
]


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=TIMEOUT) as r:
        data = r.read()
        return gzip.decompress(data) if r.headers.get('Content-Encoding') == 'gzip' else data


def metadata(url):
    return json.loads(fetch(url))


def release(repo, tag='latest'):
    return metadata('https://api.github.com/repos/' + repo + '/releases/' + ('latest' if tag == 'latest' else 'tags/' + tag))


def asset(data, predicate):
    matches = [a for a in data['assets'] if predicate(a['name'])]
    if len(matches) != 1:
        raise SetupError('Cannot uniquely select upstream asset for ' + data['tag_name'])
    selected = matches[0]
    digest = selected.get('digest') or ''
    return selected['browser_download_url'], digest.split(':', 1)[1] if digest.startswith('sha256:') else None


def gallery(publisher, name, target):
    body = json.dumps({'filters': [{'criteria': [{'filterType': 7, 'value': publisher + '.' + name}]}], 'flags': 147}).encode()
    req = urllib.request.Request('https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery', data=body,
        headers={**HEADERS, 'Content-Type': 'application/json', 'Accept': 'application/json;api-version=7.2-preview.1'})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = r.read()
        if r.headers.get('Content-Encoding') == 'gzip':
            data = gzip.decompress(data)
    extension = json.loads(data)['results'][0]['extensions'][0]
    for version in extension['versions']:
        properties = {v['key']: v['value'] for v in version.get('properties', [])}
        if version.get('targetPlatform', 'universal') != target or properties.get('Microsoft.VisualStudio.Code.PreRelease') == 'true':
            continue
        file = next(f for f in version['files'] if f['assetType'] == 'Microsoft.VisualStudio.Services.VSIXPackage')
        return file['source'], properties.get('Microsoft.VisualStudio.Services.VsixSha256'), version['version']
    raise SetupError('No stable compatible extension: ' + publisher + '.' + name + ' ' + target)


def vscode_spec():
    code = metadata('https://update.code.visualstudio.com/api/update/win32-x64-archive/stable/latest')
    return {'vscode_windows': {'path': 'assets/windows/vscode.zip', 'url': code['url'],
                               'upstream_sha256': code['sha256hash'], 'version': code['productVersion']}}


def _spec_vscode():
    return list(vscode_spec().items())


def _spec_gcc():
    builds = release('brechtsanders/winlibs_mingw')
    url, checksum = asset(builds, lambda n: n.startswith('winlibs-x86_64-posix-seh-') and n.endswith('.zip') and 'ucrt' in n and 'llvm' not in n)
    return [('gcc_windows', {'path': 'assets/windows/winlibs.zip', 'url': url,
                             'upstream_sha256': checksum, 'version': builds['tag_name']})]


def _spec_clangd():
    llvm = release('clangd/clangd')
    url, checksum = asset(llvm, lambda n: n.lower().startswith('clangd-windows') and n.endswith('.zip'))
    return [('clangd_windows', {'path': 'assets/windows/clangd.zip', 'url': url,
                                'upstream_sha256': checksum, 'version': llvm['tag_name']})]


def _spec_flclash():
    # FlClash v0.9.1 is pinned: proxy.py validates its database schema (user_version 20).
    fl = release('chen08209/FlClash', 'v0.9.1')
    url, checksum = asset(fl, lambda n: n.endswith('windows-amd64.zip'))
    return [('flclash', {'path': 'assets/windows/flclash.zip', 'url': url,
                         'upstream_sha256': checksum, 'version': fl['tag_name']})]


def _spec_static():
    chrome_id = 'cjnmckjndlpiamhfimnnjmnckgghkjbl'
    crx = ('https://clients2.google.com/service/update2/crx?response=redirect&prodversion=155.0.0.0&acceptformat=crx3&x=id%3D' + chrome_id + '%26uc')
    return [
        # The Windows launcher uses this private runtime before invoking setup.py.
        ('python_windows', {'path': 'assets/windows/python-embed.zip',
                            'url': 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip',
                            'upstream_sha256': None, 'version': '3.12.10'}),
        ('companion_edge', {'path': 'assets/browser/competitive-companion.crx', 'url': crx,
                            'upstream_sha256': None, 'version': None}),
    ]


def _spec_vsix(publisher, name):
    target = 'win32-x64' if name == 'cpptools' else 'universal'
    url, checksum, version = gallery(publisher, name, target)
    return [('vsix_' + name + '_' + target, {'path': 'assets/vsix/' + name + '-' + target + '.vsix',
                                             'url': url, 'upstream_sha256': checksum, 'version': version})]


def _spec_fonts():
    sf_repo = metadata('https://api.github.com/repos/supercomputra/SF-Mono-Font/commits/master')['sha']
    jb = release('JetBrains/JetBrainsMono')
    jb_url, jb_checksum = asset(jb, lambda n: n.startswith('JetBrainsMono-') and n.endswith('.zip'))
    nf = release('ryanoasis/nerd-fonts')
    nf_url, nf_checksum = asset(nf, lambda n: n == 'JetBrainsMono.zip')
    return [
        ('sfmono', {'path': 'assets/fonts/sfmono.zip',
                    'url': 'https://codeload.github.com/supercomputra/SF-Mono-Font/zip/' + sf_repo,
                    'upstream_sha256': None, 'version': sf_repo}),
        ('jetbrains', {'path': 'assets/fonts/jetbrains.zip', 'url': jb_url,
                       'upstream_sha256': jb_checksum, 'version': jb['tag_name']}),
        ('nerdfont', {'path': 'assets/fonts/nerdfont.zip', 'url': nf_url,
                      'upstream_sha256': nf_checksum, 'version': nf['tag_name']}),
    ]


def _spec_yaml():
    yaml_meta = metadata('https://pypi.org/pypi/PyYAML/json')
    wheel = next(f for f in yaml_meta['urls'] if f['filename'].endswith('cp312-cp312-win_amd64.whl'))
    return [('yaml_wheel', {'path': 'assets/runtime/pyyaml.whl', 'url': wheel['url'],
                            'upstream_sha256': wheel['digests']['sha256'], 'version': yaml_meta['info']['version']})]


def _spec_geo():
    # Geo databases are fetched from the rolling "latest" release; URL stays fixed.
    return [('geo_' + filename, {'path': 'assets/geodata/' + filename,
                                 'url': 'https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/' + filename,
                                 'upstream_sha256': None, 'version': None}) for filename in GEO_FILES]


def specifications():
    """Query all upstream metadata in parallel; returns {key: spec} for every Windows resource."""
    jobs = [_spec_vscode, _spec_gcc, _spec_clangd, _spec_flclash, _spec_static, _spec_fonts, _spec_yaml, _spec_geo]
    jobs += [functools.partial(_spec_vsix, publisher, name) for publisher, name in VSIX_EXTENSIONS]
    specs = {}
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futures = [pool.submit(job) for job in jobs]
    try:
        for future in concurrent.futures.as_completed(futures):
            for key, value in future.result():
                specs[key] = value
    except Exception:
        for future in futures:
            future.cancel()
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    pool.shutdown(wait=True)
    return specs


def repair_specs(lock):
    if not lock.get('resources'):
        raise SetupError('No prepared metadata to repair')
    specs = dict(lock['resources'])
    if 'clangd_windows' not in specs:
        specs['clangd_windows'] = {
            'path': 'assets/windows/clangd.zip',
            'url': 'https://github.com/clangd/clangd/releases/download/23.1.0/clangd-windows-23.1.0.zip',
            'upstream_sha256': '23412a240756a162e7b98a282f36aa2a23a88db5ce16a0cbc4fef7253768c810',
            'version': '23.1.0',
        }
    for filename in GEO_FILES:
        key = 'geo_' + filename
        if key not in specs:
            specs[key] = {'path': 'assets/geodata/' + filename,
                          'url': 'https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/' + filename,
                          'upstream_sha256': None, 'version': None}
    for publisher, name in VSIX_EXTENSIONS:
        target = 'win32-x64' if name == 'cpptools' else 'universal'
        key = 'vsix_' + name + '_' + target
        if key not in specs:
            specs[key] = {'path': 'assets/vsix/' + name + '-' + target + '.vsix',
                          'url': 'https://marketplace.visualstudio.com/_apis/public/gallery/publishers/' +
                                 publisher + '/vsextensions/' + name + '/latest/vspackage',
                          'upstream_sha256': None, 'version': None}
    return specs


def changed_keys(specs, previous):
    """Compare freshly queried specs with the lock without downloading anything."""
    updates = []
    for key, spec in specs.items():
        old = previous.get(key)
        before = (old or {}).get('version')
        after = spec.get('version')
        if old is None:
            reason = 'new'
        elif after is not None and before != after:
            reason = 'version'
        elif spec.get('upstream_sha256') and old.get('upstream_sha256') and spec['upstream_sha256'] != old['upstream_sha256']:
            reason = 'checksum'
        elif after is None and spec.get('url') != old.get('url'):
            reason = 'url'
        else:
            continue
        updates.append({'key': key, 'from': before, 'to': after, 'reason': reason})
    return updates


def update_plan(specs, updates):
    """Resolved download metadata for the changed resources only."""
    return {item['key']: specs[item['key']] for item in updates}


def download(key, spec):
    destination = BASE / spec['path']
    destination.parent.mkdir(parents=True, exist_ok=True)
    expected = spec.get('upstream_sha256')
    old = {}
    lock_path = BASE / 'resources.lock.json'
    if lock_path.exists():
        old = read_json(lock_path).get('resources', {}).get(key, {})
    digest = sha256(destination) if destination.exists() else None
    # A redirecting "latest" URL differs from the pinned redirect target on every
    # run; an unchanged upstream version plus the recorded digest is enough to reuse.
    same_version = (not expected and old.get('version') and old.get('version') == spec.get('version')
                    and digest == old.get('sha256'))
    if digest is not None and ((expected and digest == expected)
                               or (old.get('url') == spec['url'] and old.get('sha256') == digest)
                               or same_version):
        return key, {**spec, 'sha256': digest, 'bytes': destination.stat().st_size}
    temporary = destination.with_name(destination.name + '.download')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(spec['url'], headers=HEADERS), timeout=max(120, TIMEOUT)) as response:
                stream = gzip.GzipFile(fileobj=response) if response.headers.get('Content-Encoding') == 'gzip' else response
                with temporary.open('wb') as out:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
            actual = sha256(temporary)
            if expected and actual != expected:
                raise SetupError('Official checksum mismatch: ' + key)
            if spec['path'].endswith(('.zip', '.vsix')) and not zipfile.is_zipfile(temporary):
                raise SetupError('Invalid archive: ' + key)
            temporary.replace(destination)
            print('Prepared: ' + key, flush=True)
            return key, {**spec, 'sha256': actual, 'bytes': destination.stat().st_size}
        except Exception:
            if temporary.exists():
                temporary.unlink()
            if attempt == 2:
                raise
            time.sleep(2 + attempt)


def main():
    p = argparse.ArgumentParser(description='Prepare/update Windows offline resources; requires network access')
    p.add_argument('--jobs', type=int, default=3)
    p.add_argument('--repair', action='store_true', help='Reuse pinned metadata and fetch missing files; does not query new release versions')
    p.add_argument('--vscode-only', action='store_true', help='Refresh only VS Code stable using its official update API')
    p.add_argument('--check-updates', action='store_true', help='Query upstream versions only; print a JSON update list, download nothing')
    p.add_argument('--with-specs', action='store_true', help='With --check-updates: include resolved specs for the changed resources')
    p.add_argument('--from-specs', metavar='FILE', help='Download only the resolved specs in FILE (JSON, or - for stdin); skips upstream queries')
    args = p.parse_args()
    lock = read_json(BASE / 'resources.lock.json') if (BASE / 'resources.lock.json').exists() else {'resources': {}}
    if args.check_updates:
        global TIMEOUT
        TIMEOUT = 10
        if not lock.get('resources'):
            raise SetupError('resources.lock.json is missing; cannot compare versions')
        # Fail fast before querying every upstream when the network is unavailable.
        vscode_spec()
        specs = specifications()
        updates = changed_keys(specs, lock['resources'])
        result = {'checked_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'updates': updates}
        if args.with_specs:
            result['specs'] = update_plan(specs, updates)
        print(json.dumps(result, ensure_ascii=False))
        return
    if args.from_specs:
        # Reuse the metadata resolved by --check-updates; no second round of upstream API calls.
        try:
            raw = sys.stdin.read() if args.from_specs == '-' else Path(args.from_specs).read_text(encoding='utf-8')
            plan = json.loads(raw)
        except (OSError, ValueError) as exc:
            raise SetupError('Invalid update plan: ' + type(exc).__name__)
        specs = plan.get('specs') if isinstance(plan, dict) else None
        if not isinstance(specs, dict):
            raise SetupError('Invalid update plan: missing specs')
        for key, spec in specs.items():
            if not isinstance(spec, dict) or not spec.get('path') or not spec.get('url'):
                raise SetupError('Invalid update plan entry: ' + str(key))
    elif args.vscode_only:
        specs = vscode_spec()
    elif args.repair:
        specs = repair_specs(lock)
    else:
        specs = specifications()
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(args.jobs, 5))) as pool:
        futures = {pool.submit(download, k, v): k for k, v in specs.items()}
        for future in concurrent.futures.as_completed(futures):
            try:
                k, value = future.result()
                lock['resources'][k] = value
                lock['prepared_at_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
                write_json(BASE / 'resources.lock.json', lock)
            except Exception as exc:
                failures.append(futures[future])
                print('FAILED: ' + futures[future] + ' (' + type(exc).__name__ + ')', file=sys.stderr)
    if failures:
        raise SetupError('Preparation incomplete: ' + ', '.join(failures))
    print('Offline resources ready: ' + str(len(specs)))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
