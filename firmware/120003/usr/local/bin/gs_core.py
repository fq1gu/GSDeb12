"""GS700 Alpine 3.22, fixed operations only. No network listener."""
import os, time, json, subprocess, shutil, socket, struct, selectors
from pathlib import Path
LIGHT = Path('/sys/class/leds/lcd-backlight/brightness')
DARK = Path('/run/gs-dark')
SOCK = '/run/gs-panel.sock'
UID = 25002
CATALOG = {
 'mousepad':('Текстовый редактор','mousepad',32),
 'ristretto':('Просмотр фотографий','ristretto',32),
 'galculator':('Калькулятор','galculator',16),
 'xarchiver':('Архиватор','xarchiver',32),
 'xournalpp':('Рукописные заметки','xournalpp',130),
 'evince':('Чтение PDF','evince',100),
 'gimp':('Редактор изображений','gimp',320),
 'chromium':('Chromium','chromium',500),
 'firefox-esr':('Firefox ESR','firefox-esr',500),
}
def brightness(level,saver,elapsed):
    level=max(18,min(245,int(level)))
    if not saver:return level
    if elapsed>=90:return 18
    if elapsed>=30:return min(46,level)
    return min(level,108)
def allowed(cmd):
    if cmd in ['status','save on','save off']:return True
    arg=cmd.split(' ')
    if len(arg)!=2:return False
    if arg[0]=='install':return False
    return arg[0]=='light' and arg[1].isascii() and arg[1].isdigit() and 18<=int(arg[1])<=245
def check_room(package):
    free=shutil.disk_usage('/').free//1048576
    need=CATALOG[package][2]+100
    if free<need:raise ValueError(f'В системе свободно {free} МиБ. Для установки с запасом нужно {need} МиБ.')
def install(pkg):
    if pkg not in CATALOG:raise ValueError('Нет в каталоге')
    check_room(pkg)
    args=['/sbin/apk','add','--no-cache',pkg]
    result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        env={'HOME':'/root','PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C'},timeout=600,umask=0o022)
    if result.returncode:raise RuntimeError(result.stdout.decode('utf8','replace')[-250:])
    return 'Приложение установлено'
class Panel:
    def __init__(self):
        self.file=Path('/var/lib/gs-panel/preferences.json')
        self.level=125
        self.save=False
        if self.file.exists():
            data=json.loads(self.file.read_text())
            self.level=max(18,min(245,int(data['level'])))
            self.save=bool(data['save'])
        self.last=time.monotonic()
        self.dark=False
        self.child=None
        self.last_pkg=''
        self.message=''
    def tick(self):
        if self.child is not None:
            pid,status=os.waitpid(self.child,os.WNOHANG)
            if pid:
                self.child=None
                try:self.message=Path('/run/gs-package-result').read_text()
                except OSError:self.message='Установка прервана'
        if DARK.exists():
            self.dark=True
            return
        if self.dark:
            self.last=time.monotonic()
            self.dark=False
        target=brightness(self.level,self.save,time.monotonic()-self.last)
        value=int(LIGHT.read_text())
        if value>0 and value!=target:LIGHT.write_text(str(target))
    def handle(self,cmd):
        if not allowed(cmd):raise ValueError('Недоступная операция')
        if cmd.startswith('install '):
            if self.child is not None:raise ValueError('Дождись предыдущей установки')
            pkg=cmd.split()[1]
            check_room(pkg)
            result=Path('/run/gs-package-result')
            result.unlink(missing_ok=True)
            pid=os.fork()
            if not pid:
                try:
                    os.closerange(3,65536)
                    try:msg=install(pkg)
                    except Exception as exc:msg=str(exc)
                    result.write_text(msg)
                finally:os._exit(0)
            self.child=pid
            self.last_pkg=pkg
            self.message='Установка…'
        elif cmd!='status':
            if cmd.startswith('light '):self.level=int(cmd.split()[1])
            else:self.save=cmd=='save on'
            self.last=time.monotonic()
            self.file.parent.mkdir(mode=0o700,exist_ok=True)
            tmp=self.file.with_suffix('.tmp')
            tmp.write_text(json.dumps({'save':self.save,'level':self.level}))
            tmp.replace(self.file)
        return dict(level=self.level,save=self.save,installed=self.last_pkg,busy=self.child is not None,message=self.message)
def run():
    os.umask(0o077)
    panel=Panel()
    server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    server.bind(SOCK)
    os.chown(SOCK,UID,UID);os.chmod(SOCK,0o600)
    server.listen(4)
    sel=selectors.DefaultSelector()
    sel.register(server,selectors.EVENT_READ)
    for path in Path('/sys/class/input').glob('event*'):
        if (path/'device/name').read_text().strip()=='mtk-tpd':
            fd=os.open('/dev/input/'+path.name,os.O_RDONLY|os.O_NONBLOCK)
            sel.register(fd,selectors.EVENT_READ)
    next_tick=0
    while True:
        for k,_ in sel.select(.3):
            if k.fileobj!=server:
                try:os.read(k.fd,4096)
                except BlockingIOError:continue
                panel.last=time.monotonic()
                continue
            with server.accept()[0] as c:
                c.settimeout(.4)
                if struct.unpack('3i',c.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1] not in (UID,0):continue
                try:
                    raw=c.makefile('rb').readline(96)
                    if not raw.endswith(b'\n'):continue
                    result=panel.handle(raw[:-1].decode('ascii'))
                except Exception as err:result={'error':str(err)}
                try:c.sendall(json.dumps(result).encode())
                except OSError:pass
        if time.monotonic()>=next_tick:
            panel.tick()
            next_tick=time.monotonic()+.25
if __name__=='__main__':run()
