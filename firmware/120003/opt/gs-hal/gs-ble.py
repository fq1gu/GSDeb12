from board_probe import node
import os,select,time
from pathlib import Path
if not any(s.split()==['192','mtk_stp_BT_chrdev'] for s in Path('/proc/devices').read_text().splitlines()):
 raise RuntimeError('MTK Bluetooth device not registered')
fd=os.open(node('stpbt',192,0),os.O_RDWR|os.O_NONBLOCK)
def recv(t):
 if not select.select([fd],[],[],t)[0]:return b''
 return os.read(fd,2048)
def command(op,body=b''):
 cmd=b'\x01'+op.to_bytes(2,'little')+bytes([len(body)])+body
 os.write(fd,cmd)
 end=time.monotonic()+2
 while time.monotonic()<end:
  ev=recv(.4)
  if ev[:2]==b'\x04\x0e' and ev[4:6]==cmd[1:3]:
   print('opcode',hex(op),'status',ev[6])
   if ev[6]:raise RuntimeError('unsupported HCI command')
   return ev[7:]
 raise TimeoutError
try:
 print('HCI version',command(0x1001).hex())
 command(0x0c01,bytes.fromhex('ffffffffffff1f20'))
 command(0x2001,bytes.fromhex('1f00000000000000'))
 command(0x200b,bytes.fromhex('00600030000000'))
 command(0x200c,b'\x01\x01')
 try:
  seen=0
  until=time.monotonic()+6
  while time.monotonic()<until:
   b=recv(.3)
   if len(b)>=5 and b[:2]==b'\x04\x3e' and b[3]==2:seen+=b[4]
  print('passive BLE reports:',seen)
 finally:command(0x200c,b'\x00\x00')
finally:os.close(fd)
