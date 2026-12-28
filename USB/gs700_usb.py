import ctypes as c, uuid, sys, struct, subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gs_keys
import gs_terminal
u=c.WinDLL('winusb',use_last_error=True)
k=c.WinDLL('kernel32',use_last_error=True)
cfg=c.WinDLL('cfgmgr32',use_last_error=True)
k.CreateFileW.restype=c.c_void_p
def ck(ok):
 if not ok:raise c.WinError(c.get_last_error())
def paths():
 guid=c.create_string_buffer(uuid.UUID('f72fe0d4-cbcb-407d-8814-9ed673d0dd6b').bytes_le)
 for _ in range(3):
  n=c.c_ulong()
  if cfg.CM_Get_Device_Interface_List_SizeW(c.byref(n),guid,None,0):continue
  buf=c.create_unicode_buffer(n.value)
  if not cfg.CM_Get_Device_Interface_ListW(guid,None,buf,n,0):
   return [p for p in buf[:].split('\0') if '#vid_18d1&pid_4ee2&mi_01#' in p.lower()]
 raise RuntimeError('Не удалось получить список WinUSB.')
class USB:
 def __init__(self,path):
  self.d=c.c_void_p()
  self.h=c.c_void_p(k.CreateFileW(path,0xc0000000,3,None,3,0x40000000,None))
  if self.h.value==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
  try:
   ck(u.WinUsb_Initialize(self.h,c.byref(self.d)))
   self.rx=self.tx=None
   for i in range(2):
    b=c.create_string_buffer(12)
    ck(u.WinUsb_QueryPipe(self.d,0,i,b))
    kind,ep,size=struct.unpack_from('<IBxH',b)
    if kind!=2 or size not in (64,512):raise RuntimeError('Неожиданный тип USB.')
    if ep>127:self.rx=ep
    else:self.tx=ep;self.size=size
    self.timeout(ep,7000)
   if not self.rx or not self.tx:raise RuntimeError('Нет двух каналов WinUSB.')
  except BaseException:
   self.close()
   raise
 def close(self):
  if self.d.value:u.WinUsb_Free(self.d)
  k.CloseHandle(self.h)
 def timeout(self,ep,ms):
  ck(u.WinUsb_SetPipePolicy(self.d,ep,3,4,c.byref(c.c_ulong(ms))))
 def io(self,n):
  read=isinstance(n,int)
  b=c.create_string_buffer(n) if read else n
  count=c.c_ulong()
  ck((u.WinUsb_ReadPipe if read else u.WinUsb_WritePipe)(self.d,self.rx if read else self.tx,b,len(b),c.byref(count),None))
  if read:return b.raw[:count.value]
  if count.value!=len(n):raise RuntimeError('Неполная передача WinUSB.')
 def send(self,cmd,a,b,data=b''):
  v=int.from_bytes(cmd.encode(),'little')
  if len(data)>4096:raise RuntimeError('Слишком длинная команда.')
  self.io(struct.pack('<6I',v,a,b,len(data),sum(data)&0xffffffff,v^0xffffffff))
  if data:
   self.io(data)
   if len(data)%self.size==0:self.io(b'')
 def recv(self):
  t,a,b,l,s,m=struct.unpack('<4s5I',self.io(24))
  if l>4096 or m!=int.from_bytes(t,'little')^0xffffffff:raise RuntimeError('Неверный заголовок USB.')
  data=self.io(l) if l else b''
  if len(data)!=l or sum(data)!=s:raise RuntimeError('Ошибка передачи по USB.')
  return t,a,b,data
 def connect(self,request,seed):
  if not 7<=len(request)<=4000:raise RuntimeError('Слишком длинная команда.')
  self.send('CNXN',0x1000000,4096,b'gs700::v1\0')
  t,a,b,nonce=self.recv()
  if (t,a,b,len(nonce))!=(b'AUTH',1,0,32):
   raise RuntimeError('Ожидается GSDeb 12 с USB-службой из выпуска 2.0.7.')
  sig=gs_keys.sign(seed,gs_keys.message(nonce,request))
  self.send('AUTH',2,0,sig+request)
  t,a,b,data=self.recv()
  if t!=b'CNXN' or b'ro.product.model=Debian;' not in data or b'ro.product.name=GS700;' not in data:
   raise RuntimeError('Планшет не подтвердил ключ этого профиля Windows.')
  return dict(recv=self.recv,io=self.io,data=data)
 def command(self):
  self.timeout(self.rx,180000)
  if self.recv()[:3]!=(b'OKAY',1,1):raise RuntimeError('Не удалось открыть сеанс.')
  while True:
   t,a,b,data=self.recv()
   if t==b'CLSE':return
   if t!=b'WRTE':raise RuntimeError('Неожиданный ответ GS700.')
   sys.stdout.buffer.write(data)
   sys.stdout.buffer.flush()
   self.send('OKAY',1,a)
def request(args):
 if not args:return gs_terminal.request()
 cmd=' '.join(args)
 if cmd=='gs-welcome':cmd='set -- /usr/local/bin/gs-welcome; '+gs_terminal.GUI
 return ('shell:'+cmd+'\0').encode()
def main():
 if sys.argv[1:]==['--help']:
  print('gs700.cmd  |  gs700.cmd "uname -a"  |  gs700.cmd gs-welcome')
  return
 devices=paths()
 if not devices:raise RuntimeError('Нет USB-интерфейса GS700. Дождитесь загрузки Debian, проверьте кабель и драйвер.')
 if len(devices)!=1:raise RuntimeError('Оставьте подключённым только GS700.')
 seed=gs_keys.load()
 usb=USB(devices[0])
 try:
  transport=usb.connect(request(sys.argv[1:]),seed)
  if len(sys.argv)>1:usb.command()
  else:gs_terminal.run(transport)
 finally:usb.close()
if __name__=='__main__':
 try:main()
 except (OSError,RuntimeError,struct.error,subprocess.SubprocessError) as err:sys.exit('GS700: '+str(err))
