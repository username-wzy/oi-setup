"""Explicit online preparation. setup.py never downloads missing resources."""
import argparse
import concurrent.futures
import hashlib
import gzip
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lib'))
from common import BASE, SetupError, sha256, write_json, read_json

HEADERS = {'User-Agent': 'OI-Local-Setup/1.0'}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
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
    body = json.dumps({'filters':[{'criteria':[{'filterType':7,'value':publisher+'.'+name}]}], 'flags':147}).encode()
    req = urllib.request.Request('https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery', data=body,
        headers={**HEADERS, 'Content-Type':'application/json','Accept':'application/json;api-version=7.2-preview.1'})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
        if r.headers.get('Content-Encoding') == 'gzip':
            data = gzip.decompress(data)
    extension = json.loads(data)['results'][0]['extensions'][0]
    for version in extension['versions']:
        properties = {v['key']:v['value'] for v in version.get('properties',[])}
        if version.get('targetPlatform','universal') != target or properties.get('Microsoft.VisualStudio.Code.PreRelease') == 'true':
            continue
        file = next(f for f in version['files'] if f['assetType'] == 'Microsoft.VisualStudio.Services.VSIXPackage')
        return file['source'], properties.get('Microsoft.VisualStudio.Services.VsixSha256'), version['version']
    raise SetupError('No stable compatible extension: '+publisher+'.'+name+' '+target)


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
            with urllib.request.urlopen(urllib.request.Request(spec['url'], headers=HEADERS), timeout=120) as response:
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


def specifications(platforms):
    specs = {}
    def add(key, path, url, checksum=None, version=None):
        specs[key] = {'path': path, 'url': url, 'upstream_sha256': checksum, 'version': version}
    for platform in platforms:
        target = 'win32-x64-archive' if platform == 'windows' else 'linux-x64'
        code = metadata('https://update.code.visualstudio.com/api/update/' + target + '/stable/latest')
        add('vscode_' + platform, 'assets/' + platform + '/vscode.' + ('zip' if platform == 'windows' else 'tar.gz'),
            code['url'], code['sha256hash'], code['productVersion'])
        if platform == 'windows':
            builds = release('brechtsanders/winlibs_mingw')
            url, checksum = asset(builds, lambda n: n.startswith('winlibs-x86_64-posix-seh-') and n.endswith('.zip') and 'ucrt' in n and 'llvm' not in n)
            add('gcc_windows', 'assets/windows/winlibs.zip', url, checksum, builds['tag_name'])
            fl = release('chen08209/FlClash', 'v0.9.1')
            url, checksum = asset(fl, lambda n: n.endswith('windows-amd64.zip'))
            add('flclash', 'assets/windows/flclash.zip', url, checksum, fl['tag_name'])
            # The Windows launcher uses this private runtime before invoking setup.py.
            url = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip'
            add('python_windows', 'assets/windows/python-embed.zip', url, version='3.12.10')
            chrome_id = 'cjnmckjndlpiamhfimnnjmnckgghkjbl'
            url = ('https://clients2.google.com/service/update2/crx?response=redirect&prodversion=155.0.0.0&acceptformat=crx3&x=id%3D' + chrome_id + '%26uc')
            add('companion_edge', 'assets/browser/competitive-companion.crx', url)
        else:
            gcc = release('xpack-dev-tools/gcc-xpack')
            url, checksum = asset(gcc, lambda n: n.endswith('-linux-x64.tar.gz'))
            add('gcc_linux', 'assets/linux/gcc.tar.gz', url, checksum, gcc['tag_name'])
            mh = release('MetaCubeX/mihomo')
            url, checksum = asset(mh, lambda n: n.startswith('mihomo-linux-amd64-compatible-') and n.endswith('.gz'))
            add('mihomo', 'assets/linux/mihomo.gz', url, checksum, mh['tag_name'])
            with urllib.request.urlopen('https://download.mozilla.org/?product=firefox-latest-ssl&os=linux64&lang=zh-CN',timeout=60) as r:
                firefox_url = r.url
            pinned = re.search(r'/releases/([0-9][0-9.]*)/', firefox_url)
            add('firefox_linux', 'assets/linux/firefox.tar.xz', firefox_url,
                version=pinned.group(1) if pinned else None)
            gecko = release('mozilla/geckodriver')
            url, checksum = asset(gecko, lambda n: n.endswith('-linux64.tar.gz'))
            add('geckodriver', 'assets/linux/geckodriver.tar.gz', url, checksum, gecko['tag_name'])
            amo = metadata('https://addons.mozilla.org/api/v5/addons/addon/competitive-companion/')
            file = amo['current_version']['file']
            add('companion_firefox', 'assets/browser/competitive-companion.xpi', file['url'], file['hash'].split(':', 1)[1], amo['current_version']['version'])
        for publisher, name in [('ms-vscode','cpptools'), ('langningchen','cph-ng'), ('divyanshuagrawal','competitive-programming-helper'), ('ms-ceintl','vscode-language-pack-zh-hans'), ('pkief','material-icon-theme'), ('atommaterial','a-file-icon-vscode'), ('ssmi','after-dark'), ('github','github-vscode-theme'), ('cweijan','vscode-office')]:
            target = ('win32-x64' if platform == 'windows' else 'linux-x64') if name == 'cpptools' else 'universal'
            url, checksum, version = gallery(publisher, name, target)
            add('vsix_' + name + '_' + target, 'assets/vsix/' + name + '-' + target + '.vsix', url, checksum, version)
    sf_repo = metadata('https://api.github.com/repos/supercomputra/SF-Mono-Font/commits/master')['sha']
    add('sfmono', 'assets/fonts/sfmono.zip', 'https://codeload.github.com/supercomputra/SF-Mono-Font/zip/' + sf_repo, version=sf_repo)
    jb = release('JetBrains/JetBrainsMono')
    url, checksum = asset(jb, lambda n: n.startswith('JetBrainsMono-') and n.endswith('.zip'))
    add('jetbrains', 'assets/fonts/jetbrains.zip', url, checksum, jb['tag_name'])
    nf = release('ryanoasis/nerd-fonts')
    url, checksum = asset(nf, lambda n: n == 'JetBrainsMono.zip')
    add('nerdfont', 'assets/fonts/nerdfont.zip', url, checksum, nf['tag_name'])
    yaml_meta = metadata('https://pypi.org/pypi/PyYAML/json')
    wheel = next(f for f in yaml_meta['urls'] if f['filename'].endswith('cp312-cp312-win_amd64.whl'))
    add('yaml_wheel', 'assets/runtime/pyyaml.whl', wheel['url'], wheel['digests']['sha256'], yaml_meta['info']['version'])
    for filename in ('geoip.dat','geosite.dat','country.mmdb','GeoLite2-ASN.mmdb','geoip.metadb'):
        add('geo_'+filename,'assets/geodata/'+filename,'https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/'+filename)
    return specs


def main():
    p = argparse.ArgumentParser(description='Prepare official offline resources; requires network access')
    p.add_argument('--platform', choices=['windows'], default='windows')
    p.add_argument('--jobs', type=int, default=3)
    p.add_argument('--repair', action='store_true', help='Reuse pinned metadata and fetch missing VSIX; does not query new release versions')
    p.add_argument('--vscode-only', action='store_true', help='Refresh only VS Code stable using its official update API')
    args = p.parse_args()
    platforms = ['windows']
    lock = read_json(BASE / 'resources.lock.json') if (BASE / 'resources.lock.json').exists() else {'resources': {}}
    if args.vscode_only:
        specs={}
        for platform in platforms:
            target='win32-x64-archive' if platform=='windows' else 'linux-x64'
            code=metadata('https://update.code.visualstudio.com/api/update/'+target+'/stable/latest')
            specs['vscode_'+platform]={'path':'assets/'+platform+'/vscode.'+('zip' if platform=='windows' else 'tar.gz'),
                                     'url':code['url'],'upstream_sha256':code['sha256hash'],'version':code['productVersion']}
    elif args.repair:
        if not lock['resources']:
            raise SetupError('No prepared metadata to repair')
        specs=dict(lock['resources'])
        for filename in ('geoip.dat','geosite.dat','country.mmdb','GeoLite2-ASN.mmdb','geoip.metadb'):
            key='geo_'+filename
            if key not in specs:
                specs[key]={'path':'assets/geodata/'+filename,'url':'https://github.com/MetaCubeX/meta-rules-dat/releases/download/latest/'+filename,'upstream_sha256':None,'version':None}
        for platform in platforms:
            for publisher,name in [('ms-vscode','cpptools'),('langningchen','cph-ng'),('divyanshuagrawal','competitive-programming-helper'),('ms-ceintl','vscode-language-pack-zh-hans'),('pkief','material-icon-theme'),('atommaterial','a-file-icon-vscode'),('ssmi','after-dark'),('github','github-vscode-theme'),('cweijan','vscode-office')]:
                target=('win32-x64' if platform=='windows' else 'linux-x64') if name=='cpptools' else 'universal'
                key='vsix_'+name+'_'+target
                if key not in specs:
                    url,checksum,version=gallery(publisher,name,target)
                    specs[key]={'path':'assets/vsix/'+name+'-'+target+'.vsix','url':url,'upstream_sha256':checksum,'version':version}
    else:
        specs = specifications(platforms)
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
