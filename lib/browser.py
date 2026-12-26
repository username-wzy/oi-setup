import base64
import hashlib
import hmac
import io
import json
import os
import shutil
import socket
import struct
import subprocess
import time
import urllib.parse
import zipfile
from pathlib import Path
from common import *
from cdp import CDP


def edge_executable(config):
    specified = config['browser'].get('edge_executable')
    candidates = [local_path(specified)] if specified else []
    candidates += [Path(os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe',
                   Path(os.environ.get('PROGRAMFILES',r'C:\Program Files'))/'Microsoft/Edge/Application/msedge.exe']
    for p in candidates:
        if p.is_file():
            return p
    raise SetupError('Edge is missing. Install the local Edge MSI supplied in your resource folder, then rerun.')


def unpack_crx(source, destination):
    data = Path(source).read_bytes()
    if data[:4] != b'Cr24':
        raise SetupError('Invalid Chrome extension package')
    version = struct.unpack('<I', data[4:8])[0]
    if version == 3:
        offset = 12 + struct.unpack('<I', data[8:12])[0]
    elif version == 2:
        offset = 16 + sum(struct.unpack('<II', data[8:16]))
    else:
        raise SetupError('Unsupported CRX version')
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data[offset:])) as z:
        manifest = json.loads(z.read('manifest.json'))
        if manifest.get('name') != 'Competitive Companion' or manifest.get('manifest_version') != 3:
            raise SetupError('Unexpected Competitive Companion identity or manifest version')
        for info in z.infolist():
            target = (destination / info.filename).resolve()
            try:
                target.relative_to(destination.resolve())
            except ValueError:
                raise SetupError('Unsafe CRX archive')
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info))
    return manifest


class EdgeSession:
    def __init__(self, config, headless=False):
        self.config = config
        self.root = root_path(config)
        self.profile = self.root/'edge-data'
        self.profile.mkdir(parents=True, exist_ok=True)
        require_closed(profile=self.profile,process_name='msedge.exe')
        self.active = self.profile/'DevToolsActivePort'
        # Probe an existing debugging endpoint before removing a stale port file.
        if self.active.exists():
            try:
                port = int(self.active.read_text().splitlines()[0])
                with socket.create_connection(('127.0.0.1',port), timeout=.2):
                    raise SetupError('Close the dedicated Luogu Edge window before setup/login.')
            except (OSError, ValueError, IndexError):
                self.active.unlink()
        args = [edge_executable(config), '--user-data-dir='+str(self.profile),
                '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0',
                '--remote-debugging-address=127.0.0.1',
                '--load-extension='+str(self.root/'competitive-companion'), 'about:blank']
        if headless:
            args.insert(1,'--headless=new')
        self.process = subprocess.Popen([str(a) for a in args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.connection = None
        try:
            deadline = time.monotonic()+30
            while time.monotonic() < deadline:
                if self.active.exists():
                    lines = self.active.read_text().splitlines()
                    try:
                        self.connection = CDP('ws://127.0.0.1:'+lines[0]+lines[1])
                        break
                    except (OSError, ValueError, IndexError):
                        pass
                if self.process.poll() not in (None,0):
                    raise SetupError('Dedicated Edge failed to start')
                time.sleep(.1)
            if self.connection is None:
                raise SetupError('Edge debugging endpoint did not start')
            targets = self.connection.call('Target.getTargets')['targetInfos']
            self.target = next(t['targetId'] for t in targets if t['type']=='page')
            self.session = self.connection.call('Target.attachToTarget',{'targetId':self.target,'flatten':True})['sessionId']
        except Exception:
            self.close()
            raise

    def evaluate(self, expression):
        answer = self.connection.call('Runtime.evaluate', {'expression':expression,'returnByValue':True,'awaitPromise':True}, self.session)
        if 'exceptionDetails' in answer:
            raise SetupError('Browser page script failed')
        return answer.get('result',{}).get('value')

    def navigate(self, url):
        self.connection.call('Page.navigate', {'url':url},self.session)

    def close(self):
        if self.connection:
            try:
                self.connection.call('Browser.close')
            except (EOFError,OSError,RuntimeError):
                pass
            self.connection.close()
            self.connection = None
        try:
            self.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            # Only the process launched with this dedicated setup profile.
            self.process.terminate()
            self.process.wait(timeout=10)


class FirefoxSession:
    def __init__(self, config, headless=False):
        self.root = root_path(config)
        self.profile = self.root/'firefox-data'
        self.profile.mkdir(parents=True, exist_ok=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            self.port = sock.getsockname()[1]
        self.driver = subprocess.Popen([str(self.root/'browser-tools/geckodriver'), '--host','127.0.0.1','--port',str(self.port)],
                                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.base = 'http://127.0.0.1:'+str(self.port)
        self.id = None
        try:
            for _ in range(100):
                try:
                    request_json(self.base+'/status',timeout=1)
                    break
                except OSError:
                    time.sleep(.1)
            options = {'binary':str(self.root/'firefox/firefox'), 'args':['-profile',str(self.profile)] + (['-headless'] if headless else [])}
            result = request_json(self.base+'/session','POST',{'capabilities':{'alwaysMatch':{'browserName':'firefox','moz:firefoxOptions':options}}},timeout=60)
            value=result.get('value',{})
            if 'sessionId' not in value:
                raise SetupError('Firefox session could not start; close the dedicated Firefox window')
            self.id=value['sessionId']
        except Exception:
            self.close()
            raise

    def command(self, method, path, data=None):
        result = request_json(self.base+'/session/'+self.id+path,method,data,timeout=60)
        value = result.get('value')
        if isinstance(value,dict) and 'error' in value:
            raise SetupError('Firefox command failed: '+value['error'])
        return value

    def evaluate(self, expression):
        return self.command('POST','/execute/sync',{'script':'return ('+expression+');','args':[]})

    def navigate(self,url):
        self.command('POST','/url',{'url':url})

    def close(self):
        if self.id:
            try:
                self.command('DELETE','')
            except Exception:
                pass
            self.id=None
        self.driver.terminate()
        self.driver.wait(timeout=10)


def open_normal(config, url=None):
    root=root_path(config)
    if WINDOWS:
        args=[edge_executable(config),'--no-first-run','--no-default-browser-check',
              '--user-data-dir='+str(root/'edge-data'),'--load-extension='+str(root/'competitive-companion'),
              url or config['luogu']['home_url']]
    else:
        args=[root/'firefox/firefox','-no-remote','-profile',root/'firefox-data',url or config['luogu']['home_url']]
    subprocess.Popen([str(a) for a in args],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def install_companion(config):
    root=root_path(config)
    if WINDOWS:
        source=resources(config,['companion_edge'])['companion_edge']
        manifest=unpack_crx(source,root/'competitive-companion')
        # --load-extension is part of every dedicated shortcut, so no temporary
        # CDP-only installation or global enterprise policy is relied upon.
        for startup in range(2):
            session=EdgeSession(config,headless=True)
            try:
                found=[]
                for _ in range(80):
                    found=session.connection.call('Extensions.getExtensions')['extensions']
                    found=[e for e in found if Path(e['path']).resolve()==(root/'competitive-companion').resolve() and e.get('enabled')]
                    if found:
                        break
                    time.sleep(.1)
                if not found:
                    raise SetupError('Edge did not load the local extension. Upgrade Edge using a local installer or load the prepared folder once from edge://extensions.')
            finally:
                session.close()
        return {'browser':'Edge','extension':found[0]['name'],'version':found[0]['version'],'enabled_after_second_launch':True,
                'mode':'local extension loaded by dedicated shortcut'}
    source=resources(config,['companion_firefox'])['companion_firefox']
    distribution=root/'firefox/distribution'
    distribution.mkdir(exist_ok=True)
    write_json(distribution/'policies.json',{'policies':{'DisableAppUpdate':True,'DisableTelemetry':True,'DontCheckDefaultBrowser':True}})
    profile=root/'firefox-data';profile.mkdir(exist_ok=True)
    preferences={'extensions.update.enabled':False,'browser.shell.checkDefaultBrowser':False,
                 'datareporting.healthreport.uploadEnabled':False,'toolkit.telemetry.enabled':False,
                 'browser.newtabpage.enabled':False}
    (profile/'user.js').write_text(''.join('user_pref('+json.dumps(k)+', '+json.dumps(v)+');\n' for k,v in preferences.items()),encoding='utf-8')
    session=FirefoxSession(config,headless=True)
    try:
        addon_id=session.command('POST','/moz/addon/install',{'path':str(source),'temporary':False})
    finally:
        session.close()
    database=read_json(root/'firefox-data/extensions.json')
    matching=[a for a in database['addons'] if a.get('id')==addon_id and a.get('active') and a.get('signedState',0)>0]
    if not matching:
        raise SetupError('Firefox did not confirm a signed active Competitive Companion extension')
    return {'browser':'Firefox','extension':'Competitive Companion','version':matching[0]['version'],'signed':True}


def totp(secret, timestamp=None):
    algorithm,digits,period='SHA1',6,30
    if secret.startswith('otpauth://'):
        query=urllib.parse.parse_qs(urllib.parse.urlparse(secret).query)
        secret=query['secret'][0]
        algorithm=query.get('algorithm',['SHA1'])[0].upper()
        digits=int(query.get('digits',[6])[0]);period=int(query.get('period',[30])[0])
    if algorithm not in ('SHA1','SHA256','SHA512') or digits not in (6,8) or period<=0:
        raise SetupError('Unsupported TOTP parameters')
    cleaned=''.join(secret.split()).upper()
    key=base64.b32decode(cleaned+'='*((-len(cleaned))%8))
    message=struct.pack('>Q',int(time.time() if timestamp is None else timestamp)//period)
    digest=hmac.new(key,message,getattr(hashlib,algorithm.lower())).digest()
    offset=digest[-1]&15
    code=(struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%(10**digits)
    return str(code).zfill(digits)


VISIBLE_HELPERS = r'''const visible=e=>e&&e.getClientRects().length>0&&!e.disabled&&getComputedStyle(e).visibility!=='hidden';
const inputs=[...document.querySelectorAll('input')].filter(visible);
const select=q=>q?[...document.querySelectorAll(q)].find(visible):null;
const buttons=[...document.querySelectorAll('button,input[type=submit],a[role=button]')].filter(visible);
const set=(e,v)=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,v);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));};'''


def login_page_state(session,account):
    return session.evaluate('(()=>{'+VISIBLE_HELPERS+'const s='+json.dumps(account.get('selectors',{}))+''';
    const u=window._feInjection?.currentUser;
    if(u?.uid)return {kind:'user',name:u.name,uid:String(u.uid)};
    const expected='''+json.dumps(account['username'])+''';
    const link=[...document.querySelectorAll('header a[href*="/user/"],.user-nav a[href*="/user/"]')].find(a=>a.textContent.trim()===expected);
    if(link)return {kind:'user',name:expected,uid:link.getAttribute('href').split('/').pop()};
    const text=document.body?.innerText||'';
    const password=select(s.password||'input[type=password]');
    const otp=select(s.otp)||inputs.find(x=>x.autocomplete.includes('one-time-code')||(/两步|动态|验证器|TOTP/i.test(text)&&!password&&/code|otp|验证码|认证码/i.test(x.name+' '+x.placeholder)));
    const username=select(s.username||'input[autocomplete~=username],input[name=username],input[placeholder*=用户名],input[placeholder*=账号]');
    return {kind:otp?'otp':password?'password':username?'username':'manual'};})()''')


def fill_login_phase(session,phase,account,code=None):
    # Locally configurable selectors also cover later changes in the public UI.
    payload={'phase':phase,'username':account['username'],'password':account['password'],
             'code':code,'selectors':account.get('selectors',{})}
    return session.evaluate('(()=>{'+VISIBLE_HELPERS+'const v='+json.dumps(payload)+''';const s=v.selectors;
    const next=()=>select(s.username_submit)||buttons.find(b=>/^(下一步|继续|Next|Continue)$/i.test(b.textContent.trim()));
    const submit=()=>select(s.submit)||buttons.find(b=>b.type==='submit')||buttons.find(b=>/^(登\\s*录|验证|确认|继续|下一步|Sign in|Log in|Verify|Continue)$/i.test(b.textContent.trim()));
    if(v.phase==='username'){
        const e=select(s.username||'input[autocomplete~=username],input[name=username],input[placeholder*=用户名],input[placeholder*=账号]');
        const b=next();if(!e||!b)return 'unrecognized';set(e,v.username);b.click();return 'submitted';
    }
    if(v.phase==='password'){
        const e=select(s.password||'input[type=password]');if(!e)return 'unrecognized';
        const u=select(s.username||'input[autocomplete~=username],input[name=username],input[placeholder*=用户名],input[placeholder*=账号]');
        if(u)set(u,v.username);if(e.value!==v.password)set(e,v.password);
        const captcha=inputs.find(x=>/captcha|图形/i.test(x.name+' '+x.placeholder));
        if(captcha&&!captcha.value.trim())return 'waiting_captcha';
        const b=submit();if(!b)return 'unrecognized';b.click();return 'submitted';
    }
    const e=select(s.otp)||inputs.find(x=>x.autocomplete.includes('one-time-code'))||inputs.find(x=>/code|otp|验证码|认证码/i.test(x.name+' '+x.placeholder)&&!/captcha|图形/i.test(x.name+' '+x.placeholder));
    if(!e)return 'unrecognized';set(e,v.code);const b=select(s.otp_submit)||submit();if(!b)return 'unrecognized';b.click();return 'submitted';})()''')


def login_luogu(config):
    account=config['luogu']
    if not all(account.get(k) for k in ('username','password','totp_secret')):
        raise SetupError('Fill luogu.username, password and totp_secret in local config.json; no login attempted')
    # Validate the key before opening or submitting any form.
    totp(account['totp_secret'])
    session=EdgeSession(config) if WINDOWS else FirefoxSession(config)
    username_submitted=False;submitted=False;otp_submitted=False;manual_notice=False
    deadline=time.monotonic()+account.get('timeout_seconds',300)
    try:
        session.navigate(account['login_url'])
        while time.monotonic()<deadline:
            origin=session.evaluate('location.origin')
            if origin not in account.get('allowed_origins',['https://www.luogu.com.cn']):
                if origin=='null' or origin=='about:blank':
                    time.sleep(.3);continue
                raise SetupError('Login navigated outside the configured official Luogu origins; no credentials were filled')
            phase=login_page_state(session,account)
            if phase and phase.get('kind')=='user':
                expected_uid=str(account.get('uid') or '')
                if (expected_uid and phase['uid']!=expected_uid) or (not expected_uid and phase.get('name')!=account['username']):
                    raise SetupError('The dedicated browser is signed into another account; no logout performed')
                result={'account_verified':True,'uid':phase['uid']}
                break
            if phase and phase.get('kind')=='username' and not username_submitted:
                username_submitted=fill_login_phase(session,'username',account)=='submitted'
            elif phase and phase.get('kind')=='password' and not submitted:
                action=fill_login_phase(session,'password',account)
                submitted=action=='submitted'
                if action=='waiting_captcha' and not manual_notice:
                    print('密码已填入，请完成图形验证码；脚本会继续登录。',flush=True);manual_notice=True
            elif phase and phase.get('kind')=='otp' and not otp_submitted:
                remaining=30-time.time()%30
                if remaining<5:time.sleep(remaining+0.2)
                code=totp(account['totp_secret'])
                otp_submitted=fill_login_phase(session,'otp',account,code)=='submitted'
            elif not manual_notice and (submitted or (phase and phase.get('kind')=='manual')):
                print('如页面要求图形验证码或额外验证，请在专用浏览器完成；脚本会继续检测登录状态。',flush=True)
                manual_notice=True
            time.sleep(.8)
        else:
            raise SetupError('Login was not verified before timeout; credentials were not resubmitted repeatedly')
    finally:
        session.close()
    # Reopen the same persistent profile without a debugging endpoint.
    open_normal(config,account['home_url'])
    return result
