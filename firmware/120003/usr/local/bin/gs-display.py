import os,struct,socket,mmap,fcntl,select,time,sys
from pathlib import Path
fb=os.open('/dev/graphics/fb0',os.O_RDWR)
info=bytearray(fcntl.ioctl(fb,0x4600,bytes(160)))
w,h,vw,vh=struct.unpack_from('4I',info)
assert (w,h,vw)==(1024,600,1024) and info[24]==32
buf=mmap.mmap(fb,vw*vh*4)
tp=next(i for i in Path('/sys/class/input').glob('event*') if (i/'device/name').read_text().strip()=='mtk-tpd')
fd=os.open('/dev/input/'+tp.name,os.O_RDONLY|os.O_NONBLOCK)
try:fcntl.ioctl(fb,0x4611,0)
except OSError:pass
import subprocess
try: keys=subprocess.Popen(['/usr/bin/python3','-I','-u','/usr/local/bin/gs-keys.py'])
except OSError as err:print(err)
os.setgroups([]);os.setgid(25002);os.setuid(25002)
def read(n):
 b=bytearray(n);v=memoryview(b)
 while v:
  k=r.readinto(v)
  if not k:raise EOFError()
  v=v[k:]
 return b
def send(fmt,*a):s.sendall(struct.pack('>'+fmt,*a))

os.environ.update(HOME='/home/alpine',DISPLAY=':8',XAUTHORITY='/home/alpine/.Xauthority',XDG_RUNTIME_DIR='/home/alpine/.run')
pixels=memoryview(buf).cast('I')[:1024*600]
modefile=Path('/home/alpine/.config/gs-rotation')
sensor=Path('/sys/bus/platform/drivers/gsensor/sensordata')
state=Path('/home/alpine/.run/rotation')
orientation=0
def angle(x,y,z,offset=1):
 # Stock ro.sf.hwrotation=270. MC3XXX direction 7 is applied by the kernel.
 if abs(z)>8500 or max(abs(x),abs(y))<5100 or abs(abs(x)-abs(y))<2000:return None
 base=(1 if x<0 else 3) if abs(x)>abs(y) else (0 if y>0 else 2)
 return (base+offset)%4
def detect():
 try:
  choice=modefile.read_text().strip()
  if choice in ('0','1','2','3'):return int(choice)
 except OSError:pass
 try:
  x,y,z=(struct.unpack('<i',struct.pack('<I',int(i,16)&0xffffffff))[0] for i in sensor.read_text().split())
 except (ValueError,OSError):return None
 try:offset=int(modefile.with_name('gs-calibrated').read_text())
 except (OSError,ValueError):offset=1
 return angle(x,y,z,offset)
import ctypes as C
try:
 opaque=C.CDLL('/usr/local/lib/gs-pixels.so').opaque
 opaque.argtypes=[C.c_void_p,C.c_uint]
 opaque.restype=None
except (OSError,AttributeError):opaque=None
try:
 landscape=C.CDLL('/usr/local/lib/gs-pixels.so').paint_landscape
 landscape.argtypes=[C.c_void_p,C.c_void_p]+[C.c_uint]*5
 landscape.restype=None
 destptr=C.addressof(C.c_char.from_buffer(pixels))
except (OSError,AttributeError):landscape=None
try:
 transform=C.CDLL('libyuv.so.0').ARGBRotate
 transform.argtypes=[C.c_void_p,C.c_int,C.c_void_p,C.c_int,C.c_int,C.c_int,C.c_int]
except (OSError,AttributeError):transform=None
def paint(dst,rot,x,y,dx,dy,raw):
 if not dx or not dy:return
 if transform:
  left,top=((x,y),(y,600-x-dx),(1024-x-dx,600-y-dy),(1024-y-dy,x))[rot]
  srcptr=C.addressof(C.c_char.from_buffer(raw))
  dstptr=C.addressof(C.c_char.from_buffer(dst))+(top*1024+left)*4
  if transform(srcptr,4*dx,dstptr,4096,dx,dy,(0,270,180,90)[rot])==0:return
 src=memoryview(raw).cast('I')
 for j in range(dy):
  row=src[j*dx:(j+1)*dx]
  if rot==0:
   offset=(y+j)*1024+x
   dst[offset:offset+dx]=row
  elif rot==1:
   offset=(600-x-dx)*1024+y+j
   dst[offset:offset+dx*1024:1024]=row[::-1]
  elif rot==2:
   offset=(599-y-j)*1024+1024-x-dx
   dst[offset:offset+dx]=row[::-1]
  else:
   offset=x*1024+1023-y-j
   dst[offset:offset+dx*1024:1024]=row
def inverse(rot,x,y):
 return ((x,y),(599-y,x),(1023-x,599-y),(y,1023-x))[rot]
def project(a,b):
 return inverse(orientation,max(0,min(1023,round(b*1024/600))),max(0,min(599,round((1024-a)*600/1024))))
def resize(rot):
 size='600x1024' if rot%2 else '1024x600'
 subprocess.run(['/usr/bin/xrandr','--output','VNC-0','--mode',size],timeout=4,check=True)
def prepare():
 for args in [['--newmode','600x1024','49.00','600','640','704','768','1024','1027','1037','1064'],['--addmode','VNC-0','600x1024']]:
  subprocess.run(['/usr/bin/xrandr']+args,timeout=4,stderr=subprocess.DEVNULL)
def connect(rot):
 global w,h,s,r,orientation
 w,h=(600,1024) if rot%2 else (1024,600)
 s=socket.socket(socket.AF_UNIX)
 s.connect('/home/alpine/.run/fb')
 r=s.makefile('rb',buffering=0)
 read(12);s.sendall(b'RFB 003.008\n')
 assert 1 in read(read(1)[0])
 send('B',1);assert read(4)==bytes(4)
 send('B',1)
 hs=read(24);assert struct.unpack_from('>HH',hs)==(w,h)
 read(struct.unpack_from('>I',hs,20)[0])
 send('BxxxBBBBHHHBBBxxx',0,32,24,0,1,255,255,255,16,8,0)
 send('BxHii',2,2,0,-239)
 send('BBHHHH',3,0,0,0,w,h)

 orientation=rot
 state.write_text(str(rot))
def change(rot):
 global s,r
 r.close();s.close()
 try:
  if orientation%2!=rot%2:resize(rot)
  connect(rot)
 except Exception as err:
  print('Rotation fallback',repr(err),flush=True)
  resize(0);connect(0)
def point(mask,x,y):send('BBHH',5,mask,x,y)
def click(mask,x,y):
 # Deliver move, press, release in one ordered RFB write.
 s.sendall(b''.join(struct.pack('>BBHH',5,m,x,y) for m in (0,mask,0)))
prepare()
connect(0)
x=y=0;pressed=False;mode=None;start=time.monotonic();frames=0
candidate=None;since=0;due=0
while time.monotonic()-start<float(sys.argv[1]):
 clock=time.monotonic()
 if clock>=due:
  dark=os.path.exists('/run/gs-dark')
  due=clock+(.6 if dark else .12)
  new=None if dark or pressed or mode else detect()
  if candidate!=new:
   candidate=new;since=clock
  elif new is not None and new!=orientation and clock-since>=.19:
   change(new);candidate=None;since=clock;due=time.monotonic()+.23
 ready=select.select([s,fd],[],[],max(0,due-time.monotonic()))[0]
 if fd in ready:
  for seconds,micros,t,c,v in struct.iter_unpack('llHHi',os.read(fd,4096)):
   if os.path.exists('/run/gs-dark'):
    mode=None;pressed=False;continue
   if t==3 and c in (0,53):x=v
   if t==3 and c in (1,54):y=v
   if t==1 and c==330:pressed=bool(v)
   if t or c:continue
   now=seconds+micros/1000000
   if pressed:
    a,b=project(x,y)
    if not mode:
     mode='tap';sx,sy=a,b;beg=now;last=b
    elif mode=='tap' and max(abs(a-sx),abs(b-sy))>=20:
     if abs(b-sy)>abs(a-sx) and now-beg<.36 and sy>45:
      # Do not consume a tap until the first wheel event can actually fire.
      if abs(b-sy)>=34:mode='scroll'
     else:
      mode='drag';point(0,sx,sy);point(1,sx,sy)
    if mode=='drag':point(1,a,b)
    if mode=='scroll':
     while abs(b-last)>=34:
      click(8 if b>last else 16,sx,sy)
      last+=34 if b>last else -34
   elif mode:
    if mode=='tap':click(4 if now-beg>=.58 else 1,sx,sy)
    if mode=='drag':point(0,a,b)
    mode=None

 if s in ready:
  msg=read(1)[0]
  if msg==2:continue
  if msg==3:read(struct.unpack('>xxxI',read(7))[0]);continue
  assert msg==0
  for _ in range(struct.unpack('>xH',read(3))[0]):
   a,b,l,k,enc=struct.unpack('>HHHHi',read(12))
   if enc==-239:
    read(l*k*4+((l+7)//8)*k)
    continue
   assert enc==0 and a+l<=w and b+k<=h
   raw=read(l*k*4)
   if not l or not k:continue
   if landscape and orientation in (0,2):
    landscape(destptr,C.addressof(C.c_char.from_buffer(raw)),a,b,l,k,orientation==2)
    continue
   if opaque and l*k>=256:opaque(C.addressof(C.c_char.from_buffer(raw)),l*k)
   else:raw[3::4]=b'\xff'*(l*k)
   paint(pixels,orientation,a,b,l,k,raw)
  struct.pack_into('II',info,16,0,0)
  fcntl.ioctl(fb,0x4606,info)
  frames+=1
  if frames==1:print('FB ready',flush=True)
  send('BBHHHH',3,1,0,0,w,h)
print('frames',frames)
