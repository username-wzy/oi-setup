import gzip
import hashlib
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import time
import urllib.request
from pathlib import Path
from common import *


def yaml_module():
    import sys
    vendor=BASE/'lib/vendor'
    if str(vendor) not in sys.path:
        sys.path.insert(0,str(vendor))
    try:
        import yaml
        return yaml
    except ImportError:
        raise SetupError('Prepare/install the local PyYAML runtime resource first')


def yaml_config(path):
    value=yaml_module().safe_load(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(value,dict) or not any(k in value for k in ('proxies','proxy-providers')):
        raise SetupError('Expected a Clash/Mihomo YAML configuration with proxies or proxy-providers')
    return value


def proxy_paths(config):
    root=root_path(config)
    directory=root/'proxy'
    directory.mkdir(parents=True,exist_ok=True)
    token_file=directory/'controller-secret.json'
    if not token_file.exists():
        write_json(token_file,{'secret':secrets.token_hex(24)})
        lock_private(token_file)
    return directory,read_json(token_file)['secret']


def refresh(config):
    """This is an explicitly online operation, never called by offline install."""
    url=config['proxy'].get('subscription_url','')
    if not url.startswith(('https://','http://')):
        raise SetupError('Fill proxy.subscription_url in local config.json')
    target=local_path(config['proxy']['local_yaml'])
    temporary=target.with_name(target.name+'.download')
    target.parent.mkdir(parents=True,exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ClashMeta'}),timeout=60) as response:
            data=response.read(20*1024*1024+1)
        if len(data)>20*1024*1024:
            raise SetupError('Subscription configuration is too large')
        temporary.write_bytes(data)
        value=yaml_config(temporary)
        # Materialize providers too; later startup must not depend on a first fetch.
        cache=root_path(config)/'proxy/providers'
        for section in ('proxy-providers','rule-providers'):
            for name,provider in value.get(section,{}).items():
                if provider.get('type')!='http':
                    continue
                remote=provider.get('url','')
                if not remote.startswith(('https://','http://')):
                    raise SetupError('Unsupported provider URL')
                import hashlib
                filename=hashlib.sha256((section+name).encode()).hexdigest()[:20]+'.yaml'
                path=cache/filename
                path.parent.mkdir(parents=True,exist_ok=True)
                with urllib.request.urlopen(remote,timeout=60) as response:
                    payload=response.read(40*1024*1024+1)
                if len(payload)>40*1024*1024:
                    raise SetupError('Provider payload too large')
                path.write_bytes(payload)
                lock_private(path)
                # Relative files remain valid when the whole portable bundle moves.
                bundled=BASE/'assets/proxy/providers'/filename
                bundled.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(path,bundled)
                provider['type']='file';provider.pop('url',None);provider.pop('interval',None)
                provider['path']='./providers/'+filename
        temporary.write_text(yaml_module().safe_dump(value,allow_unicode=True,sort_keys=False),encoding='utf-8')
        backup(target)
        temporary.replace(target)
        lock_private(target)
    finally:
        if temporary.exists():temporary.unlink()
    return {'subscription_cached':True,'providers_cached':True,'restart_proxy_to_apply':True}


def source_config(config, directory):
    source=local_path(config['proxy']['local_yaml'])
    if not source.is_file():
        raise SetupError('Local proxy YAML is missing. Copy it to assets/proxy/config.yaml, or explicitly run refresh while online.')
    value=yaml_config(source)
    for section in ('proxy-providers','rule-providers'):
        for name,provider in value.get(section,{}).items():
            if provider.get('type')=='http':
                raise SetupError('An uncached HTTP provider remains. Run refresh while online, or provide file providers.')
            if 'path' in provider:
                origin=(source.parent/provider['path']).resolve()
                if not origin.is_file():
                    raise SetupError('A local provider cache is missing')
                folder=directory/'providers'
                folder.mkdir(exist_ok=True)
                destination=folder/(hashlib.sha256((section+name).encode()).hexdigest()[:20]+origin.suffix)
                if origin!=destination:shutil.copy2(origin,destination)
                provider['path']=str(destination)
    return value


def admin(config, action):
    root=root_path(config)
    plan=root/'admin-plan.json'
    write_json(plan,{'action':action,'source':str(root/'flclash'),'owner_pid':os.getpid(),
                     'unit_source':str(root/'proxy/oi-mihomo.service')})
    if WINDOWS:
        ps(BASE/'lib/elevate.ps1',['-Plan',str(plan)])
    else:
        result=subprocess.run(['sudo','python3',str(BASE/'lib/linux-admin.py'),str(plan)],timeout=120)
        if result.returncode:raise SetupError('Administrative service operation failed')


def copy_geodata(config,destination):
    names={'geo_geoip.dat':'GeoIP.dat','geo_geosite.dat':'GeoSite.dat',
           'geo_country.mmdb':'Country.mmdb','geo_GeoLite2-ASN.mmdb':'ASN.mmdb',
           'geo_geoip.metadb':'GEOIP.metadb'}
    for key,path in resources(config,names).items():
        target=Path(destination)/names[key]
        if target.resolve()!=path.resolve():shutil.copy2(path,target)


def cache_flclash_providers(value, profile_dir, profile_id):
    # v0.9.1 confines every provider to this derived path when building its
    # effective configuration. Populate that exact path before first startup.
    for section,kind in (('proxy-providers','proxies'),('rule-providers','rules')):
        for name,provider in value.get(section,{}).items():
            if provider.get('type')=='inline':continue
            if provider.get('type')!='file' or not provider.get('path'):
                raise SetupError('FlClash offline providers must be file or inline providers')
            source=Path(provider['path'])
            key=hashlib.md5((section+'/'+name).encode('utf-8')).hexdigest()
            target=profile_dir/'providers'/str(profile_id)/kind/key
            target.parent.mkdir(parents=True,exist_ok=True)
            if source.resolve()!=target.resolve():shutil.copy2(source,target)
            provider['path']=str(target)


def configure_windows(config):
    require_closed(process_name='FlClash.exe')
    directory,secret=proxy_paths(config)
    value=source_config(config,directory)
    data_dir=local_path(config['proxy'].get('flclash_data','%APPDATA%/com.follow/clash'))
    prefs_file=data_dir/'shared_preferences.json'
    db_file=data_dir/'database.sqlite'
    protected=Path(os.environ.get('PROGRAMFILES',r'C:\Program Files'))/'OI-Setup/FlClash'
    admin(config,'flclash-install')
    exe=protected/'FlClash.exe'
    data_dir.mkdir(parents=True,exist_ok=True)
    copy_geodata(config,data_dir)
    prefs=read_json(prefs_file) if prefs_file.exists() else {}
    key='flutter.config' if 'config' not in prefs else 'config'
    app=json.loads(prefs.get(key,'{}'))
    app.setdefault('appSettingProps',{}).update({'autoRun':False,'autoLaunch':False,'autoCheckUpdate':False})
    app.setdefault('networkProps',{}).update({'systemProxy':False,'autoSetSystemDns':False})
    app.setdefault('themeProps',{})
    backup(prefs_file)
    prefs[key]=json.dumps(app)
    write_json(prefs_file,prefs)
    ready=False
    if db_file.exists():
        with sqlite3.connect(str(db_file),timeout=3) as db:
            ready=db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='profiles'").fetchone()[0]>0
    if not ready:
        process=subprocess.Popen([str(exe)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            ready=False
            for _ in range(200):
                try:
                    with sqlite3.connect(str(db_file),timeout=.2) as db:
                        ready=db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='profiles'").fetchone()[0]>0
                    if ready:break
                except sqlite3.Error:pass
                time.sleep(.1)
            if not ready:raise SetupError('FlClash could not initialize its local database')
        finally:
            if process.poll() is None:
                process.terminate();process.wait(timeout=10)
    backup(db_file)
    profile_id=1726000000023
    with sqlite3.connect(str(db_file),timeout=3) as db:
        version=db.execute('PRAGMA user_version').fetchone()[0]
        if version!=20:raise SetupError('FlClash database schema does not match the v0.9.1 adapter')
        columns={row[1] for row in db.execute('PRAGMA table_info(profiles)')}
        row={'id':profile_id,'type':'file','label':'OI Setup','url':'','extend_type':'standard',
             'auto_update_duration_millis':86400000,'auto_update':0,'selected_map':'{}','unfold_set':'[]'}
        if not set(row)<=columns:raise SetupError('Unsupported FlClash profiles table')
        db.execute('INSERT OR REPLACE INTO profiles ('+','.join(row)+') VALUES ('+','.join('?' for _ in row)+')',tuple(row.values()))
    profile_dir=data_dir/'profiles'
    profile_dir.mkdir(exist_ok=True)
    cache_flclash_providers(value,profile_dir,profile_id)
    (profile_dir/(str(profile_id)+'.yaml')).write_text(yaml_module().safe_dump(value,allow_unicode=True,sort_keys=False),encoding='utf-8')
    prefs=read_json(prefs_file)
    app=json.loads(prefs[key])
    app['currentProfileId']=profile_id
    app.setdefault('appSettingProps',{}).update({'autoRun':True,'autoLaunch':False,'autoCheckUpdate':False})
    patch=app.setdefault('patchClashConfig',{})
    patch.update({'mixed-port':config['proxy']['mixed_port'],'allow-lan':False,'external-controller':'127.0.0.1:9090','secret':secret,'geo-auto-update':False})
    patch.setdefault('tun',{}).update({'enable':True,'device':'FlClash'})
    app.setdefault('networkProps',{}).update({'systemProxy':False,'autoSetSystemDns':False})
    prefs[key]=json.dumps(app)
    write_json(prefs_file,prefs)
    return exe


def configure_linux(config):
    directory,secret=proxy_paths(config)
    copy_geodata(config,directory)
    source=resources(config,['mihomo'])['mihomo']
    binary=directory/'mihomo'
    with gzip.open(source,'rb') as src,binary.open('wb') as dst:shutil.copyfileobj(src,dst)
    binary.chmod(0o755)
    value=source_config(config,directory)
    value.update({'mixed-port':config['proxy']['mixed_port'],'allow-lan':False,'external-controller':'127.0.0.1:'+str(config['proxy']['linux_controller_port']),'secret':secret,'geo-auto-update':False})
    value.setdefault('tun',{}).update({'enable':True,'device':'OI-TUN','stack':'system','auto-route':True,'auto-detect-interface':True,'dns-hijack':['any:53']})
    dns=value.setdefault('dns',{})
    dns.update({'enable':True,'listen':'127.0.0.1:1053'});dns.setdefault('nameserver',['223.5.5.5','1.1.1.1'])
    effective=directory/'config.yaml'
    effective.write_text(yaml_module().safe_dump(value,allow_unicode=True,sort_keys=False),encoding='utf-8')
    lock_private(effective)
    run([binary,'-t','-d',directory,'-f',effective],timeout=45)
    def quote(path):return '"'+str(path).replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'
    unit='[Unit]\nDescription=OI Setup Mihomo TUN\nAfter=network-online.target\n\n[Service]\nType=simple\nExecStart='+quote(binary)+' -d '+quote(directory)+' -f '+quote(effective)+'\nRestart=on-failure\nRestartSec=3\nNoNewPrivileges=true\nCapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW CAP_NET_BIND_SERVICE\n\n[Install]\nWantedBy=multi-user.target\n'
    (directory/'oi-mihomo.service').write_text(unit)
    return binary


def controller(config):
    _,secret=proxy_paths(config)
    port=9090 if WINDOWS else config['proxy']['linux_controller_port']
    return 'http://127.0.0.1:'+str(port),{'Authorization':'Bearer '+secret}


def status(config):
    endpoint,headers=controller(config)
    current=request_json(endpoint+'/configs',headers=headers,timeout=3)
    enabled=current.get('tun',{}).get('enable') is True
    if WINDOWS:
        # Fixed device name and an actual Up state, not merely the YAML toggle.
        state=ps(BASE/'lib/windows-status.ps1')
        interface=json.loads(state)
        route_ok=bool(interface.get('tun_up')) and bool(interface.get('routes'))
    else:
        state=json.loads(run(['ip','-json','link','show','OI-TUN']))
        route_ok=bool(state) and ('UP' in state[0].get('flags',[])) and 'OI-TUN' in run(['ip','route','show','table','all'])
    if not enabled or not route_ok:raise SetupError('TUN toggle is set but a usable TUN interface/route was not confirmed')
    return {'tun_enabled':True,'interface_and_routes_verified':True}


def start(config):
    try:
        current=status(config)
        return {**current,'already_running':True}
    except (OSError,ValueError,SetupError):pass
    if WINDOWS:
        exe=configure_windows(config)
        subprocess.Popen([str(exe)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    else:
        configure_linux(config);admin(config,'mihomo-start')
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        try:
            result=status(config)
        except (OSError,ValueError,SetupError):
            time.sleep(.5)
            continue
        try:
            if not config['proxy'].get('test_connectivity',True):
                return {**result,'connectivity_test':'not requested'}
            # Explicit proxy request also verifies that the core can carry HTTP(S).
            proxy='http://127.0.0.1:'+str(config['proxy']['mixed_port'])
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({'http':proxy,'https':proxy}))
            with opener.open(config['proxy']['test_url'],timeout=15) as response:
                result['http_status']=response.status
            result['test_url_reached_via_local_proxy']=True
            return result
        except OSError:
            break
    try:stop(config)
    except Exception:pass
    raise SetupError('Proxy/TUN verification failed; startup rollback attempted')


def stop(config):
    if WINDOWS:
        endpoint,headers=controller(config)
        try:request_json(endpoint+'/configs','PATCH',{'tun':{'enable':False}},headers,timeout=5)
        except Exception:pass
        admin(config,'flclash-stop')
    else:
        admin(config,'mihomo-stop')
    for _ in range(30):
        if WINDOWS:
            remaining=json.loads(ps(BASE/'lib/windows-status.ps1')).get('tun_up')
        else:
            result=subprocess.run(['ip','-json','link','show','OI-TUN'],capture_output=True,text=True)
            remaining=result.returncode==0 and '"UP"' in result.stdout
        if not remaining:return {'stopped':True,'tun_interface_released':True,'autostart':False}
        time.sleep(.2)
    raise SetupError('Stop was requested but the TUN interface is still up; inspect proxy state')
