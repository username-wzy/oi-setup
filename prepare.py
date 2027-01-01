"""Explicit online preparation/update for the Windows package. setup.py never downloads implicitly."""
import argparse
import concurrent.futures
import functools
import gzip
import json
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
from common import BASE, SetupError, sha256, write_json, read_json

HEADERS = {'User-Agent': 'OI-Local-Setup/2.0'}
TIMEOUT = 60
GITHUB_API = 'https://api.github.com/'
ETAG_CACHE_LIMIT = 256 * 1024
_ETAG_LOCK = threading.Lock()
_ETAG_CACHE = None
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


class RateLimited(SetupError):
    """GitHub's anonymous API quota (60 requests/hour per IP) is exhausted."""

    def __init__(self, reset_epoch=None):
        self.reset_epoch = reset_epoch
        self.reset_local = None
        if reset_epoch:
            moment = time.localtime(reset_epoch)
            pattern = '%H:%M' if time.strftime('%Y-%m-%d', moment) == time.strftime('%Y-%m-%d') else '%m-%d %H:%M'
            self.reset_local = time.strftime(pattern, moment)
        detail = 'GitHub API rate limit exceeded'
        if self.reset_local:
            detail += '; anonymous quota resets at ' + self.reset_local
        super().__init__(detail)


def reset_etag_cache():
    """Drop the in-memory conditional-request cache (also used by tests)."""
    global _ETAG_CACHE
    _ETAG_CACHE = None


def _etag_cache():
    global _ETAG_CACHE
    if _ETAG_CACHE is None:
        try:
            data = read_json(BASE / '.cache' / 'upstream-etags.json')
            _ETAG_CACHE = data if isinstance(data, dict) else {}
        except Exception:
            _ETAG_CACHE = {}
    return _ETAG_CACHE


def _save_etag_cache():
    try:
        write_json(BASE / '.cache' / 'upstream-etags.json', _etag_cache())
    except Exception:
        pass  # A read-only checkout must never break update checks.


def _rate_limited(exc):
    """Translate a GitHub 403/429 response into RateLimited when the quota is gone."""
    headers = exc.headers or {}
    if exc.code != 429 and headers.get('x-ratelimit-remaining') != '0' and not headers.get('retry-after'):
        return None
    reset = headers.get('x-ratelimit-reset')
    if reset and str(reset).isdigit():
        return RateLimited(int(reset))
    retry = headers.get('retry-after')
    if retry and str(retry).isdigit():
        return RateLimited(int(time.time()) + int(retry))
    return RateLimited()


def fetch(url):
    # GitHub sends an ETag for every API response and does not charge quota for a
    # 304 Not Modified, so remembering the last body makes repeat checks free.
    cacheable = url.startswith(GITHUB_API)
    headers = dict(HEADERS)
    cached = {}
    if cacheable:
        with _ETAG_LOCK:
            cached = dict(_etag_cache().get(url) or {})
        if cached.get('etag'):
            headers['If-None-Match'] = cached['etag']
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as r:
            data = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                data = gzip.decompress(data)
            etag = r.headers.get('ETag')
            if cacheable and etag and len(data) <= ETAG_CACHE_LIMIT:
                with _ETAG_LOCK:
                    _etag_cache()[url] = {'etag': etag, 'body': data.decode('utf-8')}
                    _save_etag_cache()
            return data
    except urllib.error.HTTPError as exc:
        if exc.code == 304 and cached.get('body') is not None:
            return cached['body'].encode('utf-8')
        if cacheable:
            limited = _rate_limited(exc)
            if limited is not None:
                raise limited from None
        raise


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


def spec_jobs():
    """(resource keys produced, producer) pairs for every Windows resource."""
    jobs = [
        (('vscode_windows',), _spec_vscode),
        (('gcc_windows',), _spec_gcc),
        (('clangd_windows',), _spec_clangd),
        (('flclash',), _spec_flclash),
        (('python_windows', 'companion_edge'), _spec_static),
        (('sfmono', 'jetbrains', 'nerdfont'), _spec_fonts),
        (('yaml_wheel',), _spec_yaml),
        (tuple('geo_' + filename for filename in GEO_FILES), _spec_geo),
    ]
    for publisher, name in VSIX_EXTENSIONS:
        target = 'win32-x64' if name == 'cpptools' else 'universal'
        jobs.append((('vsix_' + name + '_' + target,), functools.partial(_spec_vsix, publisher, name)))
    return jobs


def skipped_entry(keys, exc):
    """Describe one upstream that could not be checked; never carries URLs or secrets."""
    entry = {'resources': list(keys), 'reason': 'error', 'message': type(exc).__name__}
    if isinstance(exc, RateLimited):
        entry['reason'] = 'rate_limit'
        entry['message'] = str(exc)
        if exc.reset_local:
            entry['reset_local'] = exc.reset_local
        if exc.reset_epoch:
            entry['reset_at_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(exc.reset_epoch))
    elif isinstance(exc, OSError):
        entry['reason'] = 'network'
    return entry


def _collect_specs(tolerate):
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futures = {pool.submit(producer): keys for keys, producer in spec_jobs()}
    specs, skipped = {}, []
    try:
        for future in concurrent.futures.as_completed(futures):
            try:
                for key, value in future.result():
                    specs[key] = value
            except Exception as exc:
                if not tolerate:
                    raise
                skipped.append(skipped_entry(futures[future], exc))
    except Exception:
        for future in futures:
            future.cancel()
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    pool.shutdown(wait=True)
    return specs, skipped


def specifications():
    """Query all upstream metadata in parallel; returns {key: spec} for every Windows resource."""
    return _collect_specs(tolerate=False)[0]


def specifications_partial():
    """Like specifications(), but records unreachable/rate-limited upstreams instead of failing.

    Returns (specs, skipped). Used by --check-updates so a GitHub quota outage only
    skips the GitHub-backed resources while VS Code / Marketplace / PyPI still report.
    """
    return _collect_specs(tolerate=True)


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
        specs, skipped = specifications_partial()
        updates = changed_keys(specs, lock['resources'])
        result = {'checked_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'updates': updates,
                  'skipped': skipped}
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
