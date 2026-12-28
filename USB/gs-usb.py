"""Paired USB console. Runs as root only on an enrolled GSDeb system."""
import os,struct,subprocess,time,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gs_keys
def descriptors():
 def desc(sz):
  return bytes([9,4,0,0,2,255,66,1,1])+b''.join(struct.pack('<BBBBHB',7,5,a,2,sz,0) for a in (1,130))
 ds=desc(64)+desc(512)
 text=struct.pack('<H',0x409)+b'ADB Interface\x00'
 return struct.pack('<IIII',1,16+len(ds),3,3)+ds,struct.pack('<IIII',2,16+len(text),1,1)+text
def setup():
 gadget=Path('/sys/class/android_usb/android0')
 def write(k,v):(gadget/k).write_text(v)
 write('enable','0')
 for k,v in [('idVendor','18d1'),('idProduct','4ee2'),('iSerial','GS700DEB12USB'),('iManufacturer','General Satellite'),('iProduct','GS700 Debian'),('f_ffs/aliases','adb'),('functions','mtp,adb')]:write(k,v)
 ep=Path('/dev/usb-ffs/adb');ep.mkdir(parents=True,exist_ok=True)
 subprocess.run(['/bin/mount','-t','functionfs','adb',str(ep)],check=True)
 ctrl=os.open(ep/'ep0',os.O_RDWR)
 for v in descriptors():
  if os.write(ctrl,v)!=len(v):raise OSError('descriptors')
 r=os.open(ep/'ep1',os.O_RDWR);w=os.open(ep/'ep2',os.O_RDWR)
 write('enable','1')
 print('GS700 USB ready',flush=True)
 return ctrl,r,w
def session(r,w,key):
 def read(n):
  if not n:return b''
  v=os.read(r,n)
  if len(v)!=n:raise EOFError
  return v
 def recv():
  t,a,b,l,s,m=struct.unpack('<4s5I',read(24))
  if l>4096 or m!=0xffffffff^int.from_bytes(t,'little'):raise ValueError('header')
  data=read(l)
  if sum(data)!=s:raise ValueError('checksum')
  return t,a,b,data
 def send(t,a,b,d=b''):
  v=int.from_bytes(t,'little')
  for chunk in (struct.pack('<6I',v,a,b,len(d),sum(d),v^0xffffffff),d):
   if chunk and os.write(w,chunk)!=len(chunk):raise EOFError
 t,a,b,data=recv()
 if t!=b'CNXN' or data!=b'gs700::v1\0':
  send(b'CLSE',0,0)
  return
 challenge=os.urandom(32)
 send(b'AUTH',1,0,challenge)
 t,a,b,data=recv()
 sig,request=data[:64],data[64:]
 if (t!=b'AUTH' or a!=2 or b or not 7<=len(request)<=4000 or
     not request.startswith(b'shell:') or request[-1:]!=b'\0' or b'\0' in request[:-1] or
     not gs_keys.verify(key,gs_keys.message(challenge,request),sig)):
  send(b'CLSE',0,0)
  return
 send(b'CNXN',0x1000000,4096,b'device::ro.product.name=GS700;ro.product.model=Debian;ro.product.device=GS700;\0')
 cmd=request[6:-1]
 a=1
 send(b'OKAY',1,a)
 if cmd:
  pipe=subprocess.Popen([b'/bin/sh',b'-c',cmd],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd='/root',env={'HOME':'/root','PATH':'/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin','TERM':'dumb','LANG':'C.UTF-8'})
  try:
   while True:
    block=os.read(pipe.stdout.fileno(),4095)
    if not block:break
    send(b'WRTE',1,a,block)
    if recv()[:3]!=(b'OKAY',a,1):return
  finally:
   pipe.stdout.close()
   if pipe.poll() is None:
    try:pipe.wait(timeout=1)
    except subprocess.TimeoutExpired:pipe.terminate()
 send(b'CLSE',1,a)
 return
def main():
 pub=Path('/etc/gsdeb/usb-host.hex')
 if not pub.is_file() or pub.is_symlink() or pub.stat().st_uid or pub.stat().st_mode & 0o077:
  raise SystemExit('No owner-only USB pairing')
 key=bytes.fromhex(pub.read_text('ascii').strip())
 if len(key)!=32:raise SystemExit('Invalid pairing')
 ctrl,r,w=setup()
 while True:
  try:session(r,w,key)
  except (ValueError,EOFError,OSError):time.sleep(.3)
if __name__=='__main__':main()
