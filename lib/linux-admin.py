import json,os,shutil,subprocess,sys
from pathlib import Path
if os.geteuid()!=0:raise SystemExit('sudo is required for TUN service control')
plan=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
target=Path('/etc/systemd/system/oi-mihomo.service')
action=plan['action']
if action=='mihomo-start':
    source=Path(plan['unit_source']).resolve()
    text=source.read_text()
    if not text.startswith('[Unit]\nDescription=OI Setup Mihomo TUN\n'):
        raise SystemExit('Unexpected unit source')
    if target.exists() and not target.read_text().startswith('[Unit]\nDescription=OI Setup Mihomo TUN\n'):
        raise SystemExit('Existing service is not owned by this setup')
    shutil.copyfile(source,target);target.chmod(0o644)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','start','oi-mihomo.service'],check=True)
elif action=='runtime-debs':
    packages=[Path(p).resolve() for p in plan['packages']]
    if not packages or any(not p.is_file() or p.suffix!='.deb' for p in packages):
        raise SystemExit('Expected existing local .deb packages')
    subprocess.run(['apt-get','-y','--no-download','--no-install-recommends','install']+[str(p) for p in packages],check=True)
elif action=='mihomo-stop':
    if target.exists() and not target.read_text().startswith('[Unit]\nDescription=OI Setup Mihomo TUN\n'):
        raise SystemExit('Unexpected existing service')
    subprocess.run(['systemctl','stop','oi-mihomo.service'],check=True)
else:raise SystemExit('Unknown administrative action')
