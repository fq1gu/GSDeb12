"""GS700 only. Backup and verify before a single partition write."""
import os,sys,hashlib,subprocess as sp,shlex,re,secrets,shutil
from pathlib import Path
os.chdir(Path(__file__).resolve().parent.parent)
ADB=str(Path('02-USB/ADB/adb.exe').resolve())
def require(value,why):
 if not value:raise SystemExit('STOP: '+why)
def digest(p):
 with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify():
 for line in Path('SHA256SUMS').read_text('ascii').splitlines():
  sha,n=line.split('  ',1);require(digest(n)==sha,n)
serial=None
writing=None
verified=[]
operation=''
def stop_info():
 if writing:
  return 'Запись '+writing+' начата, проверка не завершена. Оставайтесь в TWRP. Не перезагружайтесь и не повторяйте запись.'
 if verified:return 'Запись проверена чтением: '+', '.join(verified)+'.'
 return 'Мастер не начинал запись Boot в этом запуске.'

def adb(*args):return sp.check_output([ADB,*(['-s',serial] if serial else []),*args],stdin=sp.DEVNULL,timeout=150).decode('utf8','replace').replace('\r','').strip()
class TransportError(ConnectionError):pass
def sh(s):
 marker='GSRC_'+secrets.token_hex(8)+'='
 # Android 4.x on GS700 lacks printf. Save $? before the newline separator.
 cmd='( '+s+' ) 2>&1; gs_status=$?; echo; echo '+marker+'$gs_status'
 r=adb('shell',('su -c '+shlex.quote(cmd)) if su else cmd)
 body,sep,rc=r.rpartition(marker)
 if (not sep or marker in body or (body and not body.endswith('\n'))
     or not re.fullmatch(r'[0-9]{1,3}',rc) or int(rc)>255):
  raise TransportError('ADB: missing or invalid completion marker / неполный ответ: '+(r[-400:] or 'EOF'))
 require(int(rc)==0,'ADB shell rc='+rc+' '+(body[-600:].strip() or operation or 'shell'))
 return body.strip()
def ram_hash():
 require(sh(f'wc -c < {tmp}').strip()=='16777216','incomplete image in RAM')
 result=sh('sha256sum '+tmp).split()
 require(len(result)==2 and result[1]==tmp and re.fullmatch('[a-f0-9]{64}',result[0]),'invalid SHA256 response')
 return result[0]
def readpart(name):
 global operation
 import time
 offset={'boot':472,'recovery':728}[name]
 operation='Чтение '+name
 probe=tmp+'-read'
 require(re.fullmatch('/tmp/gsdeb-[a-f0-9]+-read',probe),'Неверный временный путь')
 cmd=(f'test ! -L {probe} && test ! -L {probe}.err && dd if=/dev/block/mmcblk0 of={probe} bs=65536 skip={offset} count=256 2>{probe}.err || {{ cat {probe}.err; exit 31; }}'
      f'; rm -f {probe}.err && test "$(wc -c < {probe})" -eq 16777216 && sha256sum {probe} && rm -f {probe}')
 for attempt in range(3):
  try:
   result=sh(cmd).split()
   require(len(result)==2 and result[1]==probe and re.fullmatch('[a-f0-9]{64}',result[0]),'Некорректный ответ SHA-256 для '+name)
   operation=''
   return result[0]
  except (TransportError,sp.CalledProcessError,sp.TimeoutExpired) as exc:
   print(name,attempt+1,'/ 3',exc,flush=True)
   if attempt==2:raise
   print('Ошибка связи при чтении '+name+'. Повторяю только чтение.',flush=True)
   for _ in range(15):
    time.sleep(2)
    try:
     require(adb('shell','getprop ro.twrp.version').startswith('3.'),'Планшет вышел из TWRP')
     break
    except (TransportError,sp.CalledProcessError,sp.TimeoutExpired) as exc:pass
   else:raise
def backup(name):
 sha=readpart(name)
 f=folder/(name+'.img')
 if f.exists():require(digest(f)==sha,'Existing backup differs. Preserve the original and use a separate kit.')
 else:
  candidates=[Path('03-TWRP/SPFT-TWRP/recovery.img')] if name=='recovery' else sorted(Path('04-Backup/Readback').glob('*/boot[12].img'),reverse=True)
  match=next((p for p in candidates if p.is_file() and digest(p)==sha),None)
  if match:
   print('Найдена точная копия раздела на ПК:',match)
   shutil.copyfile(match,work)
  else:
   offset={'boot':472,'recovery':728}[name]
   sh(f'dd if=/dev/block/mmcblk0 of={tmp} bs=65536 skip={offset} count=256')
   try:adb('pull',tmp,str(work))
   finally:sh('rm -f '+tmp)
  require(digest(work)==sha and work.read_bytes().startswith(b'ANDROID!'),'backup mismatch')
  require(not f.exists(),'backup already exists')
  work.rename(f)
 require(readpart(name)==digest(f)==sha,'backup mismatch')
 (folder/(name+'.sha256')).write_text(sha)
 print('Verified',name,sha)
 return sha
def stage_image(name,img):
 global operation
 operation='Проверка образа '+name+' в оперативной памяти'
 require(img.stat().st_size==16777216 and img.read_bytes().startswith(b'ANDROID!'),'image')
 first=digest(img)
 adb('push',str(img),tmp)
 require(first==ram_hash(),'Контрольная сумма образа в памяти планшета не совпала.')
 operation=''
 return first
def power():
 level=adb('shell','cat /sys/class/power_supply/battery/capacity')
 require(level.isdigit() and 50<=int(level)<=100,'Требуется не менее 50% заряда. Подключите зарядное устройство.')
def confirm_install_boot():
 # Only repeat the prompt. Never repeat staging, formatting or a write.
 print('Для отмены введите 0. Пустая строка и опечатка не запускают запись.')
 while True:
  try:
   answer=input('Для записи boot на '+serial+' введите GSDEB12 > ').strip()
  except EOFError:
   raise SystemExit('Ввод закрыт. Запись Boot не начата.') from None
  if answer=='GSDEB12':return
  if answer=='0':raise SystemExit('Запись отменена')
  if answer:print('Код не совпал. Проверьте английскую раскладку и регистр. Повторите ввод.')
  else:print('Пустой ввод. Мастер ждёт подтверждения.')
def flash(name,img,action,cid=None):
 global writing,operation
 off={'boot':472,'recovery':728}[name]
 require(writing is None,'Запись не подтверждена')
 first=stage_image(name,img)
 if name=='boot' and action=='GSDEB12':confirm_install_boot()
 else:require(input('Для записи '+name+' на '+serial+' введите '+action+' > ').strip()==action,'Запись отменена')
 require(digest(img)==first,'image changed')
 require(first==ram_hash(),'Временный образ изменился. Запись отменена.')
 power()
 if cid is not None:require(check_card()==cid,'SD changed before Boot')
 writing=name
 operation='Запись '+name
 print('Начинаю запись раздела '+name+'. Не отключайте USB.',flush=True)
 sh(f'dd if={tmp} of=/dev/block/mmcblk0 bs=65536 seek={off} count=256 conv=notrunc && sync')
 require(readpart(name)==first,'write verification failed; stay in recovery')
 verified.append(name)
 writing=None
 print('Verified flash',name)
def check_card():
 from gs_keys import host_id
 expected=host_id()
 cid=sh('cat /sys/class/block/mmcblk1/device/cid')
 require(re.fullmatch('[a-f0-9]{32}',cid) and sh('cat /sys/class/block/mmcblk1/device/type')=='SD' and sh('cat /sys/class/block/mmcblk1p1/dev')=='179:97','microSD')
 sh('test -b /dev/block/mmcblk1p1 && mkdir -p /tmp/gsdeb-card && mount -t ext4 -o ro,noload,nosuid,nodev /dev/block/mmcblk1p1 /tmp/gsdeb-card')
 try:actual=sh('cd /tmp/gsdeb-card && test "$(cat gsdeb12-ready)" = 120003 && test -x root/usr/local/bin/gs-direct-start && test -f root/etc/gsdeb/ota.pub && test ! -e .booting && test -s root/usr/local/bin/gs-usb.py && test -s root/usr/local/bin/gs_keys.py && test ! -L root/etc/gsdeb/usb-host.hex && cat root/etc/gsdeb/usb-host.hex')
 finally:sh('umount /tmp/gsdeb-card')
 require(actual==expected,'USB key mismatch / Не совпал ключ USB. Запись Boot отменена.')
 sh("grep ' /data ext4 ' /proc/mounts >/dev/null && test -d /data/local && test -d /data/nvram")
 return cid
