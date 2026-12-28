import socket,struct,os,time,ipaddress,subprocess,stat,sys,shutil
from pathlib import Path
iface='wlan0'
net=Path('/sys/class/net/wlan0')
def call(*cmd):
 return subprocess.run(cmd,check=True,timeout=20)
def node(name,major,minor=0):
 p=Path('/dev')/name
 n=os.makedev(major,minor)
 if not p.exists():os.mknod(p,stat.S_IFCHR|0o600,n)
 if not stat.S_ISCHR(p.lstat().st_mode) or p.stat().st_rdev!=n:raise RuntimeError(name)
def radio():
 if net.exists():return
 if not Path('/dev/__properties__').exists():
  with open('/dev/__properties__','xb') as f:
   f.write(struct.pack('<4I',20,0,0x504f5250,0xfc6ed0ab))
   f.truncate(131072)
  os.chmod('/dev/__properties__',0o444)
 ram=Path('/proc/1/root')
 if not (ram/'sd/root').samefile('/') or not (ram/'init').is_file():raise RuntimeError('Not GS700 init')
 for target in ['etc/firmware','system/etc/firmware']:
  p=ram/target
  p.parent.mkdir(parents=True,exist_ok=True)
  if not p.is_symlink() and not p.exists():p.symlink_to('/sd/root/system/etc/firmware')
 if not Path('/dev/wmtdetect').exists():node('wmtdetect',154)
 if 'mtk_stp_wmt' not in Path('/proc/devices').read_text():call('/system/bin/wmt_loader')
 node('stpwmt',190);node('wmtWifi',153)
 subprocess.Popen(['/system/bin/6620_launcher','-p','/system/etc/firmware/'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 time.sleep(2)
 Path('/dev/wmtWifi').write_text('1')
 time.sleep(2)
 if not net.exists():raise RuntimeError('No wlan0')
def online():
 try:return (net/'operstate').read_text().strip()=='up'
 except OSError:return False
def lease():
 mac=bytes.fromhex((net/'address').read_text().replace(':',''))
 xid=os.urandom(4);magic=bytes.fromhex('63825363')
 header=struct.pack('!BBBB4sHH16x16s192x4s',1,1,6,0,xid,0,32768,mac,magic)
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
  s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
  s.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,b'wlan0\0')
  s.bind(('',68))
  def exchange(kind,extra=b''):
   pkt=header+bytes([53,1,kind,61,7,1])+mac+extra+bytes([55,5,1,3,6,51,54,255])
   s.sendto(pkt.ljust(300,b'\0'),('255.255.255.255',67))
   end=time.monotonic()+5
   while time.monotonic()<end:
    s.settimeout(max(.05,end-time.monotonic()))
    a,peer=s.recvfrom(4096)
    if peer[1]!=67 or a[:3]!=bytes([2,1,6]) or a[4:8]!=xid or a[28:34]!=mac or a[236:240]!=magic:continue
    opts={};i=240
    while i<len(a):
     k=a[i];i+=1
     if k==255:break
     if k==0:continue
     count=a[i];i+=1;opts[k]=a[i:i+count];i+=count
    if opts.get(53)==bytes([kind+1 if kind==1 else 5]):return a[16:20],opts
   raise TimeoutError('lease')
  offer,opts=exchange(1)
  server=opts[54]
  if len(server)!=4:raise ValueError('server')
  addr,o=exchange(3,bytes([50,4])+offer+bytes([54,4])+server)
  if o.get(54)!=server or offer!=addr:raise ValueError('server mismatch')
  ip=socket.inet_ntoa(addr);mask=socket.inet_ntoa(o[1])
  subnet=ipaddress.IPv4Network((ip,mask),strict=False)
  gw=ipaddress.IPv4Address(o[3][:4])
  if gw not in subnet or not subnet.is_private:raise ValueError('expected local subnet')
  dns=[socket.inet_ntoa(o[6][i:i+4]) for i in range(0,min(len(o[6]),12),4)]
  lifetime=struct.unpack('!I',o[51])[0]
  return ip+'/'+str(subnet.prefixlen),str(gw),dns,lifetime
def configure():
 ip,gw,dns,lifetime=lease()
 call('/sbin/ip','addr','replace',ip,'dev',iface)
 call('/sbin/ip','route','replace','default','via',gw,'dev',iface)
 Path('/etc/resolv.conf').write_text(''.join('nameserver '+d+'\n' for d in dns))
 print('DHCP',ip,lifetime,flush=True)
 return ip,lifetime
def main():
 if Path('/usr/local/sbin/gs-zram').is_file():
  try:subprocess.run(['/usr/local/sbin/gs-zram'],timeout=8,check=True)
  except (OSError,subprocess.SubprocessError) as err:print('zram',err)
 radio()
 try:
  if any(s.split()==['192','mtk_stp_BT_chrdev'] for s in Path('/proc/devices').read_text().splitlines()):
   node('stpbt',192)
   os.chown('/dev/stpbt',0,25002)
   os.chmod('/dev/stpbt',0o660)
 except OSError as err:print('BT node',err,flush=True)
 Path('/run/wpa_supplicant').mkdir(mode=0o700,exist_ok=True)
 os.chown('/run/wpa_supplicant',0,25002);os.chmod('/run/wpa_supplicant',0o750)
 current=None;client=None;renew=expiry=0
 while True:
  try:
   if not client or client.poll()!=None:
    client=subprocess.Popen(['/sbin/wpa_supplicant','-iwlan0','-Dnl80211','-c/etc/gs700/wifi.conf'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    time.sleep(4)
   now=time.monotonic()
   if current and (not online() or now>=expiry):
    subprocess.run(['/sbin/ip','addr','del',current,'dev',iface])
    current=None
   if online() and (not current or now>=renew):
    ip,life=configure()
    if current and current!=ip:subprocess.run(['/sbin/ip','addr','del',current,'dev',iface])
    current=ip;renew=now+life/2;expiry=now+life
   time.sleep(4)
  except Exception as e:
   print('network',e,flush=True);time.sleep(10)
if __name__=='__main__':main()

