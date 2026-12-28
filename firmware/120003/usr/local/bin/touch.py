import ctypes,os,socket,subprocess,sys,time,select
from pathlib import Path
def supervise(proc,channel):
    action=b'recovery'
    expires=0
    check=time.monotonic()+20
    flag=Path('/proc/1/root/sd/.booting')
    while True:
        if check and time.monotonic()>check:
            try:
                if flag.is_file() and Path('/run/gs-direct-active').exists() and Path('/run/gs-panel.sock').is_socket() and Path('/home/alpine/.run/fb').is_socket() and Path('/run/user/25002/gs-shell.pid').exists() and proc.poll() is None:
                    flag.unlink()
                    os.sync()
                    check=0
                    print('Debian startup confirmed',flush=True)
                else:check=time.monotonic()+10
            except OSError as err:
                print(err,flush=True)
                check=0
        if select.select([channel],[],[],.25)[0]:
            msg=channel.recv(32)
            if msg in (b'off',b'restart',b'recovery'):
                action=msg
                expires=time.monotonic()+180
                print('requested',action,flush=True)
        if proc.poll() is not None:
            return action if time.monotonic()<expires else b'recovery'
def main():
    channel=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
    channel.bind('/run/gs-power.sock')
    os.chmod('/run/gs-power.sock',0o600)
    os.chown('/run/gs-power.sock',25002,25002)
    Path('/var/log/gs700').mkdir(exist_ok=True)
    for service in ('gs-network.py','gs_core.py'):
        try:
            with open('/var/log/gs700/'+service+'.log','wb') as log:
                subprocess.Popen(['/usr/bin/python3','-I','-u','/usr/local/bin/'+service],stdout=log,stderr=log)
        except Exception as err:print('service failed',service,err)
    for _ in range(60):
        if Path('/run/user/25002/x-ready').exists():break
        time.sleep(.1)
    proc=subprocess.Popen(['/usr/bin/python3','-I','-u','/usr/local/bin/gs-display.py',*sys.argv[1:]])
    action=supervise(proc,channel)
    print('session ended',action,flush=True)
    time.sleep(3)
    os.sync()
    libc=ctypes.CDLL(None,use_errno=True)
    if os.path.ismount('/media/SD'):
        if libc.umount2(b'/media/SD',0):
            print('SD busy',ctypes.get_errno(),flush=True)
    os.sync()
    if action==b'recovery':return
    if os.getuid()!=0 or os.uname().machine!='armv7l':return
    libc.reboot(ctypes.c_int(0x4321fedc if action==b'off' else 0x01234567))
    print('reboot failed',ctypes.get_errno(),flush=True)
if __name__=='__main__':main()
