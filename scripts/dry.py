"""Offline checks. No ADB server, USB, raw disk handles or elevation."""
import hashlib,struct,tempfile,shutil,xml.etree.ElementTree as ET
from pathlib import Path
from audit import audit,require

def check_space(folder,minimum):
 require(shutil.disk_usage(folder).free>=minimum,'Недостаточно места / Not enough free space')
def safe_file(folder,name):
 p=folder/name
 require(name in ('emmc.img','sd.img','partition.img','transfer.gz','tools.tar') and not p.exists() and not p.is_symlink() and p.resolve().parent==folder.resolve(),'Unsafe target')
 return p
def synthetic_mbr():
 m=bytearray(512)
 m[450]=12
 struct.pack_into('<II',m,454,8192,61726720)
 m[510:]=b'\x55\xaa'
 return bytes(m)
def region(f,offset,size):
 f.seek(offset)
 b=f.read(size)
 require(len(b)==size,'Short read')
 return b
def exercise(w):
 from win_card import geometry,build_tools,rootfs
 check_space(Path.cwd(),950*1024**2)
 print('[1/7] SHA-256 + MT8127 / eMMC')
 w.checkfiles()
 import gs_keys as keys,secrets
 seed=secrets.token_bytes(32)
 pub=keys.public(seed)
 msg=keys.message(secrets.token_bytes(32),b'probe')
 sig=keys.sign(seed,msg)
 require(keys.protect(keys.protect(seed),True)==seed and keys.verify(pub,msg,sig) and not keys.verify(keys.public(secrets.token_bytes(32)),msg,sig),'USB self-check')
 print('USB • Ed25519 / DPAPI OK')
 print('[2/7] XML + scatter')
 with tempfile.TemporaryDirectory(prefix='gs-check-',dir=Path.cwd()) as temp:
  d=Path(temp)
  for action in ('read','download'):
   t=ET.fromstring(w.xml(action,d))
   jobs=t.findall('.//readback-rom-item')
   require([i.tag for i in t.find('commands')]==[{'read':'readback','download':'download-only'}[action]],'SPFT command')
   require([i.get('partition') for i in t.findall('.//rom') if i.get('enable')=='true']==(['RECOVERY'] if action=='download' else []),'SPFT selection')
   if action=='read':
    require(len(jobs)==len(w.PARTS)*2,'Readback count')
    for el,(name,off,size) in zip(jobs,w.PARTS*2):
     require(int(el.get('start-address'),0)==off and int(el.get('readback-length'),0)==size and el.get('part-id')=='8','Readback offset')
  print('[3/7] Virtual eMMC / файл eMMC')
  with safe_file(d,'emmc.img').open('x+b') as f:
   f.truncate(64*1024**2)
   backups={}
   for n,off,sz in w.PARTS:
    f.seek(off);f.write(hashlib.sha256(n.encode()).digest()* (sz//32))
    backups[n]=region(f,off,sz)
   initial=w.kit.digest(f.name)
   for n,off,sz in w.PARTS:
    require(region(f,off,sz)==backups[n],'Backup mismatch')
   def write(n,p):
    _,off,sz=next(x for x in w.PARTS if x[0]==n)
    data=p.read_bytes()
    require(len(data)==sz and data.startswith(b'ANDROID!'),'Image format')
    f.seek(off);f.write(data);f.flush()
    require(region(f,off,sz)==data,'Verification failed')
   write('recovery',w.TWRP)
   print('[4/7] Virtual MBR + microSD / проверка разметки')
   sd=safe_file(d,'sd.img')
   sd.write_bytes(w.win_card.new_mbr(61734912))
   require(geometry(sd.read_bytes())==(8192,61726720),'MBR')
   build_tools(safe_file(d,'tools.tar'))
   print('[5/7] SHA-256 / transfer restart + archive audit')
   target=safe_file(d,'transfer.gz')
   with rootfs.open('rb') as src,target.open('xb') as dest:
    dest.write(src.read(2*1024**2))
   with rootfs.open('rb') as src,target.open('ab') as dest:
    require(src.read(target.stat().st_size)==target.read_bytes(),'Prefix')
    shutil.copyfileobj(src,dest,2*1024**2)
   require(w.kit.digest(target)==w.kit.digest(rootfs),'Archive mismatch')
   report=audit(target)
   require(not report['flags'],'Review image: '+str(report['flags']))
   print('Debian:',report['files'],'files / файлов')
   print('[6/7] Virtual Boot / проверка записи в файл')
   write('boot',w.BOOT)
   print('[7/7] Virtual restore / восстановление в файле')
   for n,off,sz in w.PARTS[:2]:
    f.seek(off);f.write(backups[n])
   f.flush()
   require(w.kit.digest(f.name)==initial,'Rollback mismatch')
 print('DRY RUN OK. Проверка завершена. Планшет не изменён. / No device changes.')
