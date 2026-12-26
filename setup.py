"""Local installation orchestrator. No implicit resource or package downloads."""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'lib'))
from common import *
from environment import extensions_for, ui_options, UI_CHOICES, UI_DEFAULTS, UI_TITLES, install_software, import_profile, install_fonts, verify_compiler
from browser import install_companion, login_luogu, open_normal, edge_executable
import proxy


def required(target, config):
    names=['vscode_'+target,'gcc_'+target,'sfmono','jetbrains','nerdfont','yaml_wheel']
    names+=['geo_'+name for name in ('geoip.dat','geosite.dat','country.mmdb','GeoLite2-ASN.mmdb','geoip.metadb')]
    names+=['python_windows','flclash','companion_edge'] if target=='windows' else ['firefox_linux','geckodriver','mihomo','companion_firefox']
    names += ['vsix_'+name+'_'+(('win32-x64' if target=='windows' else 'linux-x64') if name=='cpptools' else 'universal') for _,name in extensions_for(config)]
    return names


def check(config,target):
    ui=ui_options(config)
    found=resources(config,required(target,config))
    profile=read_json(BASE/config['profile'])
    settings=json.loads(json.loads(profile['settings'])['settings'])
    if settings.get('C_Cpp.default.cppStandard')!='c++23':raise SetupError('Profile must use C++23')
    return {'target':target,'resources_verified':len(found),'downloads_during_install':False,'ui':ui}


def install_control(config):
    root=root_path(config)
    control=root/'control'
    control.mkdir(parents=True,exist_ok=True)
    for name in ('setup.py','config.example.json','resources.lock.json'):
        src=BASE/name;dest=control/name
        if src.resolve()!=dest.resolve():shutil.copy2(src,dest)
    profile_source=local_path(config['profile'])
    if profile_source!=(control/'profile.code-profile').resolve():shutil.copy2(profile_source,control/'profile.code-profile')
    if (BASE/'lib').resolve()!=(control/'lib').resolve():
        shutil.copytree(BASE/'lib',control/'lib',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
    source=local_path(config['proxy']['local_yaml'])
    if source.is_file():
        destination=control/'assets/proxy/config.yaml'
        destination.parent.mkdir(parents=True,exist_ok=True)
        value=proxy.source_config(config,destination.parent)
        backup(destination)
        destination.write_text(proxy.yaml_module().safe_dump(value,allow_unicode=True,sort_keys=False),encoding='utf-8')
        lock_private(destination)
    installed_config=json.loads(json.dumps(config))
    installed_config['profile']='profile.code-profile'
    installed_config['proxy']['local_yaml']='assets/proxy/config.yaml'
    write_json(control/'config.json',installed_config)
    lock_private(control/'config.json')
    if WINDOWS:
        stage_extract(resources(config,['python_windows'])['python_windows'],root/'runtime')
    else:
        entry=read_json(BASE/'resources.lock.json')['resources']['mihomo']
        source=local_path(entry['path'])
        target=control/entry['path']
        target.parent.mkdir(parents=True,exist_ok=True)
        if source!=target.resolve():shutil.copy2(source,target)
    for key,entry in read_json(BASE/'resources.lock.json')['resources'].items():
        if not key.startswith('geo_'):continue
        source=local_path(entry['path']);target=control/entry['path']
        target.parent.mkdir(parents=True,exist_ok=True)
        if source!=target.resolve():shutil.copy2(source,target)
    return control


def shortcuts(config):
    root=root_path(config)
    control=install_control(config)
    python=root/'runtime/python.exe' if WINDOWS else Path(shutil.which('python3') or sys.executable)
    code=root/'vscode'/('Code.exe' if WINDOWS else 'code')
    code_args=['--user-data-dir',str(root/'code-data'),'--extensions-dir',str(root/'extensions'),'--locale',ui_options(config)['locale']]
    if not WINDOWS:
        import shlex
        wrapper=root/'start-code.sh'
        wrapper.write_text('#!/bin/sh\n. '+shlex.quote(str(root/'env.sh'))+'\nexec '+shlex.quote(str(code))+' '+' '.join(shlex.quote(x) for x in code_args)+' "$@"\n',encoding='utf-8')
        wrapper.chmod(0o755)
        code=wrapper;code_args=[]
    browser=edge_executable(config) if WINDOWS else root/'firefox/firefox'
    browser_args=['--no-first-run','--no-default-browser-check','--user-data-dir='+str(root/'edge-data'),'--load-extension='+str(root/'competitive-companion'),config['luogu']['home_url']] if WINDOWS else ['-no-remote','-profile',str(root/'firefox-data'),config['luogu']['home_url']]
    items=[('VS Code OI',code,code_args),('Luogu',browser,browser_args)]
    for title,command in [('Proxy Start','proxy-start'),('Proxy Stop','proxy-stop'),('Proxy Status','proxy-status'),('Luogu Login','login'),('OI Control','menu')]:
        items.append((title,python,[str(control/'setup.py'),command,'--config',str(control/'config.json')]))
    if WINDOWS:
        plan=root/'shortcuts.json'
        write_json(plan,[{'name':name,'target':str(exe),'arguments':subprocess.list2cmdline(args),'directory':str(root)} for name,exe,args in items])
        ps(BASE/'lib/shortcuts.ps1',['-Plan',str(plan)])
    else:
        import shlex
        apps=Path.home()/'.local/share/applications'
        apps.mkdir(parents=True,exist_ok=True)
        for name,exe,args in items:
            # Desktop Exec uses its own quoting, not shell expansion.
            quote=lambda value:'"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('`','\\`').replace('$','\\$').replace('%','%%')+'"'
            text='[Desktop Entry]\nType=Application\nName='+name+'\nExec='+' '.join(quote(x) for x in [exe]+args)+'\nTerminal='+('false' if name in ('VS Code OI','Luogu') else 'true')+'\nCategories=Development;\n'
            destination=apps/('oi-'+name.lower().replace(' ','-')+'.desktop')
            destination.write_text(text);destination.chmod(0o755)
    return {'shortcuts':len(items),'local_control':str(control)}


def open_code(config):
    root=root_path(config)
    args=[str(root/'vscode'/('Code.exe' if WINDOWS else 'code')),'--user-data-dir',str(root/'code-data'),
          '--extensions-dir',str(root/'extensions'),'--locale',ui_options(config)['locale']]
    child_env=None
    if not WINDOWS:
        wrapper=root/'start-code.sh'
        if wrapper.is_file():
            args=[str(wrapper)]
        else:
            # Shortcuts not generated yet: still export the local toolchain environment.
            child_env=os.environ.copy()
            child_env['PATH']=str(root/'compiler/bin')+':'+str(root/'vscode/bin')+':'+child_env.get('PATH','')
            child_env['LD_LIBRARY_PATH']=str(root/'compiler/lib')+':'+str(root/'compiler/lib64')+':'+child_env.get('LD_LIBRARY_PATH','')
    subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=child_env)


def configure(config,path):
    import getpass
    account=config['luogu']
    account['username']=input('洛谷用户名（留空保留）：').strip() or account['username']
    account['uid']=input('洛谷 UID（建议填写，用于核对账号；留空保留）：').strip() or account.get('uid','')
    account['password']=getpass.getpass('洛谷密码（留空保留）：') or account['password']
    account['totp_secret']=getpass.getpass('TOTP 原始密钥或 otpauth 地址（留空保留）：') or account['totp_secret']
    config['proxy']['subscription_url']=getpass.getpass('代理订阅地址（留空保留）：') or config['proxy']['subscription_url']
    ui=config.setdefault('ui',{})
    for key in ('theme','editor_font','terminal_font','solver','icon_theme','locale'):
        current=ui.get(key) or UI_DEFAULTS[key]
        print('\n'+UI_TITLES[key]+'（当前：'+current+'）')
        for i,(value,label) in enumerate(UI_CHOICES[key],1):
            print('  %d) %s%s'%(i,label,'  ←当前' if value==current else ''))
        raw=input('编号（留空保留）：').strip()
        if raw.isdigit() and 1<=int(raw)<=len(UI_CHOICES[key]):
            ui[key]=UI_CHOICES[key][int(raw)-1][0]
        elif raw:
            raise SetupError('无效选择：'+raw)
    write_json(path,config);lock_private(path)
    return {'saved_to_local_file':True,'ui':ui_options(config)}


def menu(config):
    options={'1':proxy.start,'2':proxy.stop,'3':proxy.status,'4':login_luogu,'5':open_code,'6':open_normal,'7':proxy.refresh}
    print('1 启动代理 / TUN\n2 停止代理\n3 检查代理状态\n4 洛谷登录\n5 打开 VS Code OI\n6 打开洛谷\n7 联网更新订阅\n0 退出')
    key=input('请选择：').strip()
    return options[key](config) if key in options else {'closed':True}


def main():
    parser=argparse.ArgumentParser(description='OI 本地环境安装与控制')
    parser.add_argument('command',nargs='?',default='install',choices=['install','resume','check','configure','login','browser-open','code-open','proxy-start','proxy-stop','proxy-status','refresh','menu'])
    parser.add_argument('--config',default=str(BASE/'config.json'))
    parser.add_argument('--target',choices=['windows'],help='check only: target platform (Windows x64)')
    parser.add_argument('--steps',help='software,profile,fonts,browser,compiler,shortcuts,proxy,login')
    args=parser.parse_args()
    config_path=Path(args.config).resolve()
    if not config_path.exists():
        shutil.copy2(BASE/'config.example.json',config_path)
    config=read_json(config_path)
    lock_private(config_path)
    if args.command=='check':
        print(json.dumps(check(config,args.target or PLATFORM),ensure_ascii=False,indent=2));return 0
    if args.target and args.target!=PLATFORM:raise SetupError('--target is supported only for resource checks')
    if platform.machine().lower() not in ('amd64','x86_64'):raise SetupError('This package targets x64 Windows')
    root=root_path(config)
    os.environ['PATH']=str(root/'compiler/bin')+os.pathsep+os.environ.get('PATH','')
    if not WINDOWS:os.environ['LD_LIBRARY_PATH']=str(root/'compiler/lib')+':'+str(root/'compiler/lib64')+':'+os.environ.get('LD_LIBRARY_PATH','')
    commands={'configure':lambda:configure(config,config_path),'login':lambda:login_luogu(config),'browser-open':lambda:open_normal(config),'code-open':lambda:open_code(config),
              'proxy-start':lambda:proxy.start(config),'proxy-stop':lambda:proxy.stop(config),'proxy-status':lambda:proxy.status(config),'refresh':lambda:proxy.refresh(config),'menu':lambda:menu(config)}
    if args.command in commands:
        result=commands[args.command]()
        print(json.dumps(result or {'done':True},ensure_ascii=False,indent=2));return 0
    print('检查本地安装资源；不会下载缺失项。',flush=True)
    check(config,PLATFORM)
    tasks={'software':install_software,'profile':import_profile,'fonts':install_fonts,'browser':install_companion,'compiler':verify_compiler,'shortcuts':shortcuts,'proxy':proxy.start,'login':login_luogu}
    selected=args.steps.split(',') if args.steps else list(tasks)
    if any(k not in tasks for k in selected):raise SetupError('Unknown install step')
    report_path=root/'setup-report.json'
    report=read_json(report_path) if report_path.exists() else {'steps':{}}
    if args.command=='resume':selected=[k for k in selected if report['steps'].get(k,{}).get('status')!='passed']
    for name in selected:
        print('执行：'+name,flush=True)
        try:
            result=tasks[name](config)
            report['steps'][name]={'status':'passed','result':result}
            print('完成：'+name,flush=True)
        except Exception as exc:
            # Only SetupError strings are designed to be free of private URLs/keys.
            detail=str(exc) if isinstance(exc,SetupError) else type(exc).__name__+'; inspect local environment and retry this step'
            report['steps'][name]={'status':'needs_attention','detail':detail}
            print('需要处理：'+name+' - '+detail,flush=True)
        report['updated_at_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
        write_json(report_path,report)
    return 0 if all(report['steps'].get(name,{}).get('status')=='passed' for name in selected) else 2


if __name__=='__main__':
    try:sys.exit(main())
    except (SetupError,OSError,ValueError) as exc:
        print('失败：'+(str(exc) if isinstance(exc,SetupError) else type(exc).__name__),file=sys.stderr)
        sys.exit(1)
