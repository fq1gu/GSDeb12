#!/usr/bin/python3
import os,select,stat,struct,subprocess,shutil,time
from pathlib import Path
def node(src,dst):
    maj,minor=map(int,(src/'dev').read_text().split(':'))
    dst.parent.mkdir(exist_ok=True,parents=True)
    dev=os.makedev(maj,minor)
    if not dst.exists():os.mknod(dst,stat.S_IFCHR|0o600,dev)
    st=dst.lstat()
    if not stat.S_ISCHR(st.st_mode) or st.st_rdev!=dev:raise OSError('device mismatch')
worker=None
def volume(step):
    global worker
    try:
        if worker is None or worker.poll() is not None:
            worker=subprocess.Popen(['/usr/local/bin/gs-volume','--keys'],user=25002,group=25002,extra_groups=[],stdin=subprocess.PIPE,bufsize=0,
              env=dict(HOME='/home/alpine',DISPLAY=':8',XAUTHORITY='/home/alpine/.Xauthority',XDG_RUNTIME_DIR='/run/user/25002',LANG='ru_RU.UTF-8',PATH='/usr/local/bin:/usr/bin:/bin'))
        worker.stdin.write(step.encode())
    except OSError as err:print('volume',err,flush=True)
def timeout():
    try:n=int(Path('/etc/gs-screen-timeout').read_text())
    except (OSError,ValueError):return 60
    return n if n==0 or 5<=n<=86400 else 60
def main():
    fds=[]
    for name in ('video4linux','sound','net','mmc_host'):
        print('hardware',name,[x.name for x in Path('/sys/class',name).glob('*')],flush=True)
    for name in ('/proc/asound/cards','/proc/devices','/proc/misc'):
        if Path(name).exists():
            print([v for v in Path(name).read_text().splitlines() if name.endswith('cards') or any(k in v.lower() for k in ['audio','eac','camera','wmt'])],flush=True)
    for src in Path('/sys/class/input').glob('event*'):
        try:
            if (src/'device/name').read_text().strip()=='mtk-tpd':continue
            mask=int(''.join(x.zfill(8) for x in (src/'device/capabilities/key').read_text().split()),16)
            if not any(mask>>key & 1 for key in (114,115,116)):continue
            dst=Path('/dev/input')/src.name
            node(src,dst)
            fds.append(os.open(dst,os.O_RDONLY|os.O_NONBLOCK))
            print('buttons',src.name,flush=True)
        except (OSError,ValueError) as e:print(e,flush=True)
    ctl=Path('/sys/class/sound/controlC0')
    if ctl.exists():node(ctl,Path('/dev/snd/controlC0'))
    light=Path('/sys/class/leds/lcd-backlight/brightness')
    level=125
    repeating={}
    activity=time.monotonic()
    limit=timeout()
    refresh=activity+1
    try:
        held=None
        long=False
        tp=next(p for p in Path('/sys/class/input').glob('event*') if (p/'device/name').read_text().strip()=='mtk-tpd')
        touch=os.open('/dev/input/'+tp.name,os.O_RDONLY|os.O_NONBLOCK)
        fds.append(touch)
        def display(on):
            marker=Path('/run/gs-dark')
            if on:
                light.write_text(str(level))
                marker.unlink(missing_ok=True)
            else:
                marker.touch()
                light.write_text('0')
        while fds:
            for fd in select.select(fds,[],[],.04 if held is not None or repeating else .5)[0]:
                buf=os.read(fd,4096)
                if not buf:fds.remove(fd);continue
                for _,__,kind,key,value in struct.iter_unpack('=llHHi',buf):
                    if fd==touch:
                        if kind in (1,3):activity=time.monotonic()
                        if kind==1 and key==330 and value==0:Path('/run/gs-tap').touch()
                        continue
                    if kind!=1 or key not in (114,115,116):continue
                    now=time.monotonic()
                    activity=now
                    if key==116:
                        if value==1 and held is None:
                            held=now;long=False
                            old=int(light.read_text())
                            if old>0:level=old
                        elif value==0 and held is not None:
                            if not long:
                                if now-held>=.75:
                                    display(True);Path('/run/gs-menu-request').touch()
                                else:display(not old)
                            held=None
                        continue
                    if value==0:repeating.pop(key,None)
                    elif value==1 and key not in repeating:
                        repeating[key]=(now+.48,now+4)
                        volume('+' if key==115 else '-')
            now=time.monotonic()
            for key,(due,end) in list(repeating.items()):
                if now>=end:del repeating[key]
                elif now>=due:
                    activity=now
                    volume('+' if key==115 else '-')
                    repeating[key]=(now+.16,end)
            if now>=refresh:
                configured=timeout()
                if configured!=limit:activity=now
                limit=configured;refresh=now+1
            if limit and held is None and now-activity>=limit and not Path('/run/gs-dark').exists():
                old=int(light.read_text())
                if old>0:level=old
                display(False)
            if held is not None and not long and time.monotonic()-held>=.75:
                long=True
                display(True)
                Path('/run/gs-menu-request').touch()
    finally:
        Path('/run/gs-dark').unlink(missing_ok=True)
        if light.exists() and int(light.read_text())==0:light.write_text(str(level))
if __name__=='__main__':main()
