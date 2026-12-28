"""Interactive GS700 console. The tablet worker runs only inside an authenticated shell."""
import codecs
import ctypes as c
import os
import queue
import shlex
import struct
import sys
import threading
import time

GUI = r'''(
 cd /home/alpine || exit 1
 if [ ! -r .Xauthority ] || [ ! -S /tmp/.X11-unix/X8 ]; then
  echo "GS700: Xfce :8 is not ready" >&2
  exit 1
 fi
 session=$(pgrep -u 25002 -x xfce4-session | head -1)
 bus=$(tr '\000' '\n' <"/proc/$session/environ" | sed -n 's/^DBUS_SESSION_BUS_ADDRESS=//p')
 [ -n "$bus" ] || exit 1
 /usr/sbin/runuser -u alpine -- /usr/bin/env HOME=/home/alpine DISPLAY=:8 XAUTHORITY=/home/alpine/.Xauthority XDG_RUNTIME_DIR=/run/user/25002 DBUS_SESSION_BUS_ADDRESS="$bus" LANG=ru_RU.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin "$@"
)'''

WORKER = r'''
import os,pty,signal,termios,struct,select,fcntl,sys
def packet():
 signal.alarm(15)
 p=os.read(rx,512)
 if len(p)!=512 or p[:4]!=b'GST1':
  if len(p)==24 and p[:4]==b'CNXN':os.read(rx,struct.unpack_from('<I',p,12)[0])
  os._exit(1)
 return struct.unpack_from('<HHH',p,4),p[10:]
def size(fd,rows,cols):
 fcntl.ioctl(fd,termios.TIOCSWINSZ,struct.pack('HHHH',rows,cols,0,0))
rx=os.open('/dev/usb-ffs/adb/ep1',os.O_RDONLY)
tx=os.open('/dev/usb-ffs/adb/ep2',os.O_WRONLY)
(rows,cols,n),data=packet()
pid,fd=pty.fork()
if not pid:
 signal.alarm(0)
 size(0,rows,cols)
 os.environ.update(TERM='xterm-256color',LANG='C.UTF-8',USER='root',LOGNAME='root',SHELL='/bin/bash')
 os.environ['BASH_FUNC_gs-gui%%']='() { '+GUI+'\n}'
 os.environ['BASH_FUNC_gs-welcome%%']='() { gs-gui /usr/local/bin/gs-welcome "$@"\n}'
 os.execv('/bin/bash',['-bash','-i'])
size(fd,rows,cols)
last=(rows,cols)
try:
 while True:
  if (rows,cols)!=last:
   size(fd,rows,cols)
   last=(rows,cols)
  if n==65535:break
  if n:os.write(fd,data[:n])
  out=b''
  if select.select([fd],[],[],.012)[0]:
   try:out=os.read(fd,4094)
   except OSError:break
   if not out:break
  if os.write(tx,(struct.pack('<H',len(out))+out).ljust(4096,b'\0'))!=4096:break
  (rows,cols,n),data=packet()
finally:
 os.close(fd)
 try:os.kill(pid,signal.SIGHUP)
 except ProcessLookupError:pass
 os.waitpid(pid,0)
 os.write(tx,b'\xff\xff'+bytes(4094))
'''

class Console:
 def __init__(self):
  self.k=c.WinDLL('kernel32',use_last_error=True)
  self.k.GetStdHandle.restype=c.c_void_p
  self.handles=[c.c_void_p(self.k.GetStdHandle(i)) for i in (-10,-11)]
  self.modes=[]
  self.q=queue.Queue()
  self.decode=codecs.getincrementaldecoder('utf8')('replace')
 def __enter__(self):
  try:
   for i,h in enumerate(self.handles):
    mode=c.c_ulong()
    if not self.k.GetConsoleMode(h,c.byref(mode)):
     raise RuntimeError('Откройте gs700 в окне PowerShell или CMD.')
    self.modes.append(mode.value)
    flags=((mode.value & ~0x67)|0x280) if i==0 else (mode.value|5)
    if not self.k.SetConsoleMode(h,flags):raise c.WinError(c.get_last_error())
   threading.Thread(target=self.reader,daemon=True).start()
   return self
  except BaseException:
   self.__exit__()
   raise
 def __exit__(self,*args):
  for h,mode in zip(self.handles,self.modes):self.k.SetConsoleMode(h,mode)
 def reader(self):
  buf=c.create_unicode_buffer(256)
  n=c.c_ulong()
  while self.k.ReadConsoleW(self.handles[0],buf,255,c.byref(n),None) and n.value:
   self.q.put(buf[:n.value].encode('utf-8','replace'))
  self.q.put(None)
 def input(self):
  try:return self.q.get_nowait()
  except queue.Empty:return b''
 def size(self):
  cols,rows=os.get_terminal_size(1)
  return max(rows,1),max(cols,1)
 def output(self,b):
  sys.stdout.write(self.decode.decode(b))
  sys.stdout.flush()

def request():
 cmd='shell:exec python3 -I -c '+shlex.quote('GUI='+repr(GUI)+'\n'+WORKER)
 return cmd.encode()+b'\0'

def session(usb,console):
 recv,io=usb['recv'],usb['io']
 if recv()[:3]!=(b'OKAY',1,1):raise RuntimeError('USB не открыл терминал')
 pending=b''
 while True:
  if not pending:pending=console.input()
  if pending is None:n=65535;pending=b''
  else:n=min(len(pending),502)
  io((struct.pack('<4sHHH',b'GST1',*console.size(),n)+pending[:502]).ljust(512,b'\0'))
  pending=pending[502:]
  reply=io(4096)
  if len(reply)!=4096:raise RuntimeError('Сеанс USB прерван')
  count=struct.unpack_from('<H',reply)[0]
  if count==65535:
   if recv()[0]!=b'CLSE':raise RuntimeError('Ошибка завершения USB')
   return
  if count:console.output(reply[2:2+count])

def run(usb):
 if b'ro.product.model=Debian;' not in usb['data']:
  raise RuntimeError('Для терминала нужен GS700 с Debian.')
 print('GS700  |  Debian  |  USB  |  root     Выход: exit или Ctrl+D',flush=True)
 with Console() as terminal:session(usb,terminal)
