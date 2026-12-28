"""Windows host. The only formatting target is the removable GS700 SD partition."""
from pathlib import Path
import gs_keys
import tempfile,hashlib,tarfile,struct,io,time,re,subprocess
rootfs=Path('05-microSD/GSDeb12-root.tar.gz')
base='/tmp/gs12'
def need(ok,why):
 if not ok:raise SystemExit('STOP: '+why)
def build_tools(out):
 libs='ld-linux-armhf.so.3 libc.so.6 libe2p.so.2.3 libuuid.so.1.3.0 libblkid.so.1.1.0 libcom_err.so.2.1 libext2fs.so.2.4 libselinux.so.1 libpcre2-8.so.0.11.2 libacl.so.1.1.2301'
 want={'usr/lib/arm-linux-gnueabihf/'+n:'.so.'.join([n.split('.so.')[0],n.split('.so.')[1].split('.')[0]]) for n in libs.split()}
 want.update({'usr/bin/tar':'tar','usr/bin/gzip':'gzip','usr/sbin/mke2fs':'mke2fs','usr/sbin/e2fsck':'e2fsck','etc/mke2fs.conf':'mke2fs.conf'})
 def entry(t,n,b):
  m=tarfile.TarInfo(n)
  m.mode=0o755
  m.mtime=946684800
  m.size=len(b)
  t.addfile(m,io.BytesIO(b))
 with tarfile.open(out,'w',format=tarfile.USTAR_FORMAT) as pack,tarfile.open(rootfs,'r|gz') as src:
  for m in src:
   if m.name in want:
    need(m.isfile(),'unexpected helper type')
    entry(pack,want.pop(m.name),src.extractfile(m).read())
    if not want:break
  need(not want,'missing helpers '+repr(want))
  buf=io.BytesIO()
  with tarfile.open(fileobj=buf,mode='w') as t:entry(t,'test-'+'x'*120,b'GS700')
  entry(pack,'probe.tar',buf.getvalue())
  entry(pack,'run.sh',Path('05-microSD/card-twrp.sh').read_bytes())
def geometry(mbr):
 need(len(mbr)==512 and mbr[510:]==b'\x55\xaa','MBR required')
 start,size=struct.unpack_from('<II',mbr,454)
 need(mbr[450] in [11,12,131] and not any(mbr[462:510]),'one primary FAT32 or Linux partition required')
 need(start>=2048 and start%8==0 and size>=15625000 and start+size<=2**32,'partition too small or misaligned')
 return start,size
def fresh_session(sh):
 # Only rotate the wizard's RAM workspace. Never remove card files here.
 phase=sh('if test -f /tmp/gs12/status; then cat /tmp/gs12/status; else echo NONE; fi')
 need(phase in ('NONE','READY','FAILED'),'На планшете ещё идёт операция '+phase+'. Дождитесь завершения. Не отключайте USB.')
 if sh('if test -d /tmp/gs12; then echo YES; else echo NO; fi')!='YES':return
 need(not re.search(r'(?:run[.]sh (?:test|format|unpack)|mke2fs|e2fsck|dd .*of=card/|/tmp/gs12/(?:tar|gzip))',sh('ps')),'На карте ещё идёт операция. Дождитесь завершения.')
 sh('test ! -L /tmp/gs12 && test ! -L /tmp/gs12/card')
 mounted=[l.split() for l in sh('cat /proc/self/mountinfo').splitlines() if len(l.split())>5 and l.split()[4].startswith('/tmp/gs12/')]
 if mounted:
  need(len(mounted)==1 and mounted[0][2:5]==['179:97','/','/tmp/gs12/card'],'Неизвестная точка монтирования. Запись отменена.')
  sh('sync && umount /tmp/gs12/card')
 need('/tmp/gs12/' not in sh('cat /proc/self/mountinfo'),'Карта всё ещё занята.')
 # Rotate instead of recursively deleting any directory. Keep only the last log.
 sh('cd /tmp && test ! -e gs12-retired && test ! -L gs12-retired && mv gs12 gs12-retired')
 sh('cd /tmp/gs12-retired && rm -f tools.tar part test.img test.gz probe.tar mke2fs.conf ld-linux-armhf.so.3 lib*.so.* gzip tar mke2fs e2fsck run.sh archive.sha256 next next.tmp active status && if test -f log; then mv -f log /tmp/gs12-last.log; fi')
 sh('cd /tmp/gs12-retired && test ! -L testroot && if test -d testroot; then rm -f testroot/test-* && rmdir testroot; fi && if test -d card; then rmdir card; fi && cd /tmp && rmdir gs12-retired')
 print('Прошлые временные файлы сброшены. Резервные копии не изменены.')

def new_mbr(sectors):
 need(15625000+8192<=sectors<=0xffffffff,'microSD size outside MBR range')
 raw=bytearray(512)
 raw[446:454]=bytes.fromhex('00 fe ff ff 0c fe ff ff')
 struct.pack_into('<II',raw,454,8192,(sectors-8192)//8*8)
 raw[510:]=bytes.fromhex('55 aa')
 geometry(raw)
 return bytes(raw)
def initialize_blank(adb,sh,cid,serial,read_sector):
 need(re.fullmatch('[a-f0-9]{32}',cid),'CID')
 sd='/sys/class/block/mmcblk1'
 disk='/dev/block/mmcblk1'
 sectors=int(sh('cat '+sd+'/size'))
 new=new_mbr(sectors)
 guard=(f'test "$(cat {sd}/device/type)" = SD && test "$(cat {sd}/device/cid)" = {cid} && '
        f'test "$(cat {sd}/dev)" = 179:96 && test "$(cat {sd}/size)" = {sectors} && '
        f'test -b {disk} && test ! -L {disk} && test ! -e {sd}p1 && '
        'test "$(cat /sys/class/power_supply/battery/capacity)" -ge 50 && '
        'test -r /proc/self/mountinfo && ! grep -q " 179:96 " /proc/self/mountinfo')
 sh(guard+' && which blockdev && blockdev --help 2>&1 | grep -q rereadpt')
 need(read_sector(1)==bytes(512) and read_sector(sectors-1)==bytes(512),'Unexpected partition metadata')
 print('GS700 microSD',sh('cat '+sd+'/device/name'),sh('cat '+sd+'/device/serial'),cid,sectors//2048,'MiB')
 need(input('Создать MBR на пустой microSD? / Create MBR on blank microSD? PARTITION-SD > ').strip()=='PARTITION-SD','Cancelled')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'mbr'
  p.write_bytes(new)
  remote='/tmp/gs-mbr-'+hashlib.sha256(new).hexdigest()[:16]
  sh('test ! -e '+remote+' && test ! -L '+remote)
  adb('push',str(p),remote)
  need(sh('sha256sum '+remote).split()[0]==hashlib.sha256(new).hexdigest(),'USB checksum')
  need(read_sector(0)==bytes(512),'MBR changed')
  sh(guard+f' && dd if={remote} of={disk} bs=512 count=1 conv=notrunc && sync && rm -f {remote} && blockdev --rereadpt {disk}')
  need(read_sector(0)==new,'Failed MBR verification')
 return new
def prepare(adb,sh,digest,serial,resume=False):
 public=gs_keys.host_id(create=True)
 need(re.fullmatch('[a-f0-9]{64}',public),'USB public key')
 cid=sh('cat /sys/class/block/mmcblk1/device/cid')
 need(re.fullmatch('[a-f0-9]{32}',cid) and sh('cat /sys/class/block/mmcblk1/device/type')=='SD','microSD')
 def sector(i):
  return subprocess.check_output([str(Path('02-USB/ADB/adb.exe').resolve()),'-s',serial,'exec-out',f'dd if=/dev/block/mmcblk1 bs=512 skip={i} count=1 2>/dev/null'],timeout=20)
 raw=sector(0)
 if raw==bytes(512) and not resume:
  need(sh("if test -f /data/local/gsdeb12.cid; then cat /data/local/gsdeb12.cid; else echo NEW; fi") in ('NEW',cid),'different card already bound')
  raw=initialize_blank(adb,sh,cid,serial,sector)
 start,size=geometry(raw)
 need(sh('cat /sys/class/block/mmcblk1p1/dev')=='179:97','wrong SD node')
 need(str(start)==sh('cat /sys/class/block/mmcblk1p1/start') and str(size)==sh('cat /sys/class/block/mmcblk1p1/size'),'MBR mismatch')
 need(start+size<=int(sh('cat /sys/class/block/mmcblk1/size')),'partition exceeds disk')
 args=f'{cid} {size} {start}'
 model=sh('cat /sys/class/block/mmcblk1/device/name')
 number=sh('cat /sys/class/block/mmcblk1/device/serial')
 print('GS700 microSD /dev/block/mmcblk1p1 %.2f GiB, model %s, serial %s, CID %s'%(size/2097152,model,number,cid),flush=True)
 def state(name):
  return sh(f'if test -f {base}/{name}; then cat {base}/{name}; else echo NONE; fi')
 def push(p,n):
  adb('push',str(p),base+'/'+n)
  need(sh('sha256sum '+base+'/'+n).split()[0]==digest(p),'USB checksum')
 def reconnect():
  print('Потеря USB. Переподключите кабель в TWRP, не закрывая это окно. Жду до 10 минут.',flush=True)
  for _ in range(120):
   time.sleep(5)
   try:
    need(sh('getprop ro.twrp.version').startswith('3.') and state('active')==cid and sh('cat /sys/class/block/mmcblk1/device/cid')==cid,'Устройство или сеанс изменились.')
    return
   except (ConnectionError,subprocess.CalledProcessError,subprocess.TimeoutExpired):pass
  raise SystemExit('USB недоступен. Для продолжения передачи используйте пункт 8 в том же сеансе TWRP.')
 def log():
  print(sh(f'if test -f {base}/log; then tail -30 {base}/log; fi'))
 with tempfile.TemporaryDirectory() as temp:
  p=Path(temp)/'tools.tar'
  first=0
  chunk=2*1024*1024
  if resume:
   if state('active')==cid and state('status')=='READY':
    need(state('archive.sha256')==digest(rootfs),'Unverified card archive')
    return cid
   need(state('active')==cid and state('status')=='NONE','Нет незавершённой передачи в этом сеансе TWRP.')
   sh(f'cd {base} && test ! -L card && test ! -L card/source.gz && test -f card/source.gz && test ! -e card/gsdeb12-ready && grep -q " 179:97 / {base}/card rw," /proc/self/mountinfo')
   need(sh('sha256sum '+base+'/run.sh').split()[0]==digest(Path('05-microSD/card-twrp.sh')),'Изменился сценарий TWRP.')
   length=int(sh('stat -t '+base+'/card/source.gz').split()[1])
   need(0<=length<=rootfs.stat().st_size,'Размер архива на карте не совпадает.')
   first=length//chunk
   if first:
    print('Проверяю уже записанную часть архива...',flush=True)
    h=hashlib.sha256()
    with rootfs.open('rb') as previous:
     for _ in range(first):h.update(previous.read(chunk))
    remote=sh(f'dd if={base}/card/source.gz bs=65536 count={first*32} 2>/dev/null | sha256sum')
    need(remote.split()[0]==h.hexdigest(),'Повреждена записанная часть. Продолжение отменено.')
   print('Продолжаю без форматирования с байта',first*chunk,flush=True)
  else:
   fresh_session(sh)
   need(sh("if test -f /data/local/gsdeb12.cid; then cat /data/local/gsdeb12.cid; else echo NEW; fi") in ('NEW',cid),'different card already bound')
   need(' /data ext4 rw,' in sh('cat /proc/mounts'),'Mount Data read-write first')
   need(' 179:97 ' not in sh('cat /proc/self/mountinfo'),'Unmount Micro SD in TWRP Mount')
   print('Проверяю инструменты до форматирования...',flush=True)
   build_tools(p)
   sh(f'mkdir -p {base} && cd {base} && test ! -e active && test ! -e card')
   push(p,'tools.tar')
   try:sh(f'cd {base} && tar -xf tools.tar && sh run.sh test >log 2>&1 && grep -q TOOLS_OK log')
   except BaseException:log();raise
   print('ВНИМАНИЕ! Все файлы раздела microSD будут удалены. Проверьте копию.')
   need(input('Для очистки microSD введите ERASE-SD > ')=='ERASE-SD','Отменено')
   need(sh('cat /sys/class/block/mmcblk1/device/cid')==cid,'Card changed before format')
   try:sh(f'sh {base}/run.sh format {args} >{base}/log 2>&1')
   except BaseException:log();raise
  total=(rootfs.stat().st_size+chunk-1)//chunk
  with rootfs.open('rb') as src:
   part=Path(temp)/'part'
   src.seek(first*chunk)
   for i in range(first,total):
    part.write_bytes(src.read(chunk))
    for attempt in range(5):
     try:
      push(part,'part')
      sh(f'cd {base} && grep -q " 179:97 / {base}/card rw," /proc/self/mountinfo && test "$(cat /sys/class/block/mmcblk1/device/cid)" = {cid} && test ! -L card/source.gz && dd if=part of=card/source.gz bs=65536 seek={32*i} conv=notrunc')
      break
     except (ConnectionError,subprocess.CalledProcessError,subprocess.TimeoutExpired):
      if attempt==4:raise
      reconnect()
    print('USB %d / %d  %.1f%%  %.1f MiB'%(i+1,total,100*src.tell()/rootfs.stat().st_size,src.tell()/1048576),flush=True)
  sh(f'cd {base} && (nohup setsid sh run.sh unpack {args} {digest(rootfs)} {public} >log 2>&1 </dev/null & sleep 2) && test -f status')
  for i in range(600):
   try:phase=state('status')
   except (ConnectionError,subprocess.CalledProcessError,subprocess.TimeoutExpired):
    reconnect()
    continue
   if phase=='READY':
    print('GSDeb 12 microSD ready')
    return cid
   if phase not in ('CHECKING','EXTRACTING','COMPARING','FILESYSTEM'):
    log();raise SystemExit('STOP: SD preparation incomplete')
   if i%4==0:print({'CHECKING':'Проверка SHA-256','EXTRACTING':'Распаковка Debian','COMPARING':'Сравнение файлов','FILESYSTEM':'Проверка ext4'}[phase],flush=True)
   time.sleep(5)
  raise SystemExit('Timeout. Check /tmp/gs12/log and /tmp/gs12/status before rebooting.')
