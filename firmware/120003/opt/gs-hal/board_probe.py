import os,stat,select,time,re
from pathlib import Path
def node(name,major,minor):
 p='/dev/'+name
 number=os.makedev(major,minor)
 if not os.path.exists(p):os.mknod(p,stat.S_IFCHR|0o600,number)
 st=os.lstat(p)
 assert stat.S_ISCHR(st.st_mode) and st.st_rdev==number
 return p
def system(name,dev):
 maj,num=map(int,Path('/sys/class/'+dev+'/dev').read_text().split(':'))
 return node(name,maj,num)
def probe():
 for n,d in [('eac','misc/eac'),('kd_camera_hw','sensordrv/kd_camera_hw'),('camera-pipemgr','camera-pipemgr/camera-pipemgr')]:
  try:
   p=system(n,d)
   fd=os.open(p,os.O_RDONLY|os.O_NONBLOCK)
   print(n,'opened')
   os.close(fd)
  except Exception as e:print(n,e)
 print('headset',Path('/sys/class/switch/h2w/state').read_text().strip())
 assert re.search(r'^\s*192 mtk_stp_BT_chrdev$',Path('/proc/devices').read_text(),re.M)
 p=node('stpbt',192,0)
 fd=os.open(p,os.O_RDWR|os.O_NONBLOCK)
 try:
  for cmd in ['01011000','01031000']:
   print('HCI command',cmd,'sent',os.write(fd,bytes.fromhex(cmd)))
   if not select.select([fd],[],[],3)[0]:print('timeout');break
   b=os.read(fd,256)
   print('event',b.hex())
   if not b.startswith(bytes.fromhex('040e')):break
 finally:os.close(fd)
if __name__=='__main__':probe()
