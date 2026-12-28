"""GS700 Windows wizard. No writes in diagnostic mode."""
import os,sys,subprocess as sp,time,re,hashlib,shutil,ctypes,datetime,xml.etree.ElementTree as ET
from pathlib import Path
VERSION='2.0.7'
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path[:0]=[str(ROOT/'01-Check'),str(ROOT/'05-microSD'),str(ROOT/'USB')]
import install as kit
import win_card
TWRP=Path('03-TWRP/SPFT-TWRP/recovery.img')
SCATTER=TWRP.with_name('MT8127_Android_scatter.txt')
FT=Path('03-TWRP/SP-Flash-Tool').resolve()
STOCK='dff43d14b825a8dd93c3454ce62fe498da7b14a664174b1ed1efe29645f1d74a'
TW='161b96a927325d08a7ec9ef324f286b847025066818b0dcf438c69bcbb9a8e9d'
BOOT=Path('06-GSDeb12/GSDeb12-boot.img')
PARTS=[('boot',0x1d80000,0x1000000),('recovery',0x2d80000,0x1000000),('nvram',0x400000,0x500000)]
EXTRA=[('pro_info',0x100000,0x300000),('protect_f',0x900000,0xa00000),('protect_s',0x1300000,0xa00000)]
PARTS+=EXTRA
def need(ok,msg):
 if not ok: raise SystemExit(msg)
stage='Запуск'
def step(n,title):
 global stage
 stage=f'{n}/7 {title}'
 print('\n'+'='*62+'\n[%s/7]  %s\n'%(n,title))
class Cancelled(SystemExit):pass
def enter(msg):
 if input(msg+'  [Enter, 0 — выход] ').strip():raise Cancelled('Отменено.')
def launch(path):os.startfile(str(Path(path).resolve()))
def validate_scatter(text):
 need('platform: MT8127' in text and 'storage: EMMC' in text,'MT8127 / eMMC required')
 tables={}
 for block in text.split('- partition_index:')[1:]:
  row=dict(line.strip().split(': ',1) for line in block.splitlines() if ': ' in line.strip())
  name=row['partition_name'].lower()
  need(name not in tables and row['is_download']==('true' if name=='recovery' else 'false'),'Unsafe scatter flags')
  tables[name]=row
 need('nvdata' not in tables,'Unexpected NVDATA layout. Unsupported revision.')
 for n,off,size in PARTS:
  r=tables['bootimg' if n=='boot' else n]
  need(r['region']=='EMMC_USER' and int(r['physical_start_addr'],0)==int(r['linear_start_addr'],0)==off and int(r['partition_size'],0)==size,'Partition mismatch '+n)
def checkfiles():
 step(1,'Проверка комплекта GSDeb 12 • 120003')
 need(not sp.run(['tasklist.exe','/FI','IMAGENAME eq flash_tool.exe','/NH'], capture_output=True, check=True).stdout.lower().count(b'flash_tool.exe'), 'SP Flash Tool уже открыт. Дождитесь окончания операции и закройте его перед новым запуском.')
 kit.verify()
 need(kit.digest(TWRP)==TW,'Повреждён образ TWRP.')
 parts=SCATTER.read_text().split('- partition_index:')[1:]
 enabled=[x for x in parts if 'is_download: true' in x]
 need(len(enabled)==1 and all(v in enabled[0] for v in ['SYS10','partition_name: RECOVERY','file_name: recovery.img','physical_start_addr: 0x2d80000','partition_size: 0x1000000','region: EMMC_USER']),'Ошибка scatter.')
 validate_scatter(SCATTER.read_text())
 print('Контрольные суммы совпадают. В scatter выбран только RECOVERY.')
def state():
 rows=[x.split() for x in sp.check_output([kit.ADB,'devices'],timeout=12).decode(errors='replace').splitlines()[1:] if x.strip()]
 need(len(rows)<=1,'Подключено несколько устройств. Оставьте только GS700.')
 if not rows:return None
 sn,mode=rows[0][:2]
 need(re.fullmatch('[a-zA-Z0-9_-]+',sn),'Неизвестный серийный номер.')
 if mode not in ('device','recovery'):return mode
 kit.serial=sn
 v=kit.adb('shell','getprop ro.twrp.version')
 if re.match(r'^\d+[.]\d+[.]\d+',v):
  if v!='3.1.0 by Jemmini' or kit.adb('shell','getprop ro.product.model').strip().upper()!='GS700':return 'other'
  return 'TWRP'
 if mode=='recovery':return 'other'
 if kit.adb('shell','getprop ro.product.model').strip().upper()!='GS700':return 'other'
 boot=kit.adb('shell','cat /sys/class/BOOT/BOOT/boot/boot_mode 2>/dev/null').strip()
 if boot=='4' or re.search(r'/system/bin/factory(?:_en)?(?:\s|$)',kit.adb('shell','ps')):return 'Factory Mode'
 if boot!='0':return 'other'
 if kit.adb('shell','getprop sys.boot_completed').strip()!='1':return 'Android starting'
 return 'Android'
def factory_message():
 print('Factory Mode. Мастер остановлен. Не выбирайте Clear eMMC.')
 print('Отсоедините USB. Удерживайте питание до выключения и отпустите.')
 print('Включите без кабеля только питанием. Не нажимайте громкость.')
 print('На экране Android подключите USB и снова запустите Install-GS700-Linux.cmd.')
 print('Если TWRP уже записан, выберите 3. Повторять запись не нужно.')
def transition():
 try:return state()
 except (sp.CalledProcessError,sp.TimeoutExpired):return 'offline' 
def validate_layout(layout):
 rows=[line.split() for line in layout.splitlines() if line.strip()]
 need(not any(row[0].lower()=='nvdata' for row in rows),'Unexpected NVDATA layout. Unsupported revision.')
 for n,off,length in PARTS:
  name='bootimg' if n=='boot' else n
  matches=[row for row in rows if row[0]==name]
  msg='Разметка планшета отличается. '+name
  need(len(matches)==1 and len(matches[0])>=6,msg)
  row=matches[0]
  node='/dev/block/mmcblk0'+{'protect_f':'p2','protect_s':'p3'}.get(n,'')
  need(all(re.fullmatch(r'0[xX][a-fA-F0-9]+',v) for v in row[1:3])
       and int(row[1],16)==length and int(row[2],16)==off and row[3:6]==['2',node,'USER'],msg)
def device_tag():
 # Many GS700 units share their ADB serial. Do not store the raw eMMC ID.
 cid=kit.sh('cat /sys/class/block/mmcblk0/device/cid')
 need(re.fullmatch('[a-f0-9]{32}',cid),'Invalid eMMC CID')
 return hashlib.sha256((kit.serial+' '+cid).encode('ascii')).hexdigest()
def recorded_tag(folder):
 path=folder/'device.sha256'
 return path.read_text('ascii').strip() if path.is_file() else None
def identify(mode):
 need(mode in ('TWRP','Android'),'Не найден поддерживаемый GS700.')
 kit.su=False
 need(kit.sh('cat /sys/class/block/mmcblk0/size')=='7534592','Другая ревизия eMMC.')
 validate_layout(kit.sh('cat /proc/dumchar_info'))
 if mode=='Android':
  need(kit.adb('shell','getprop ro.build.display.id')=='MT8127_Q721H2C15.2014110802','Сборка Android другой ревизии.')
 else:
  need('uid=0' in kit.sh('id') and 'recovery' in kit.adb('shell','ps'),'Нет прав TWRP.')
 level=kit.sh('cat /sys/class/power_supply/battery/capacity')
 print('GS700 •',mode,'•',kit.serial,'• заряд',level+'%')
 if not level.isdigit() or not 50<=int(level)<=100:print('Нужен заряд от 50 до 100%. Запись заблокирована.')
def xml(action,folder):
 root=ET.Element('flashtool-config',version='2.0')
 g=ET.SubElement(root,'general')
 for tag,value in [('chip-name','MT8127'),('storage-type','EMMC'),('download-agent',FT/'MTK_AllInOne_DA.bin'),('scatter',SCATTER.resolve()),('authentication',''),('certification','')]:
  ET.SubElement(g,tag).text=str(value)
 rom=ET.SubElement(g,'rom-list')
 ET.SubElement(rom,'rom',index='10',partition='RECOVERY',enable='true' if action=='download' else 'false').text=str(TWRP.resolve())
 ET.SubElement(g,'connection',{'type':'BromUSB','high-speed':'false','power':'AutoDetect','without-battery':'false','timeout-count':'120000','com-port':''})
 ET.SubElement(g,'checksum-level').text='usb'
 cmds=ET.SubElement(root,'commands')
 if action=='download':ET.SubElement(ET.SubElement(cmds,'download-only'),'da-download-all')
 else:
  need(action=='read','Неизвестная операция SP Flash Tool.')
  rb=ET.SubElement(cmds,'readback')
  ET.SubElement(rb,'physical-readback',{'is-physical-readback':'false'})
  items=ET.SubElement(rb,'readback-list')
  index=0
  for i,(name,start,size) in enumerate(PARTS*2):
   if (folder/(name+str(i//len(PARTS)+1)+'.img')).exists():continue
   attr={'start-address':hex(start),'readback-length':hex(size),'readback-index':str(index),'readback-enable':'true','readback-flag':'NUTL_READ_PAGE_ONLY','addr-flag':'NUTL_ADDR_LOGICAL','part-id':'8'}
   index+=1
   ET.SubElement(items,'readback-rom-item',attr).text=str((folder/(name+str(i//len(PARTS)+1)+'.img')).resolve())
 return ET.tostring(root,encoding='utf-8',xml_declaration=True)
def stop_android(tag):
 print('Сохраните открытые документы. Для проверки без выключения введите 0.')
 enter('Выключить подключённый GS700?')
 need(transition()=='Android' and device_tag()==tag,'Подключение изменилось. Переход отменён.')
 identify('Android')
 kit.power()
 try:sp.run([kit.ADB,'-s',kit.serial,'shell','reboot -p'],stdin=sp.DEVNULL,timeout=15,capture_output=True,check=True)
 except (sp.TimeoutExpired,sp.CalledProcessError) as exc:print('ADB power-off:',exc)
 for _ in range(12):
  if transition() is None:break
  time.sleep(1)
 else:print('Android не выполнил команду. Выключите планшет через меню питания.')
 enter('Отсоедините USB. Убедитесь, что планшет выключен. Пока не подключайте кабель.')
def open_manual():
 print('Открываю ручной вариант. Не запускайте две копии Flash Tool одновременно.')
 launch('INSTALL-RU.txt')
 print(SCATTER)
 print('Download Only / RECOVERY. Never use Format All.')
def confirmed(action,data):
 marker={'download':'Download Succeeded.','read':'Readback Succeeded.'}[action]
 return marker in data and 'All command exec done!' in data
READ_TRIES=3
def preloader_present():
 import ctypes as c
 api=c.WinDLL('cfgmgr32')
 count=c.c_ulong()
 for _ in range(3):
  need(api.CM_Get_Device_ID_List_SizeW(c.byref(count),None,0x100)==0,'Не удалось проверить порты Windows.')
  buf=c.create_unicode_buffer(count.value+1024)
  if api.CM_Get_Device_ID_ListW(None,buf,len(buf),0x100)==0:
   return any(x.upper().startswith(('USB\\VID_0E8D&PID_2000','USB\\VID_0E8D&PID_0003','USB\\VID_0E8D&PID_2001')) for x in buf[:].split('\0'))
 raise SystemExit('Не удалось получить список подключённых устройств Windows.')
def wait_disconnect():
 print('Отключите кабель от GS700. Пока старый порт занят, следующая попытка не расходуется.',flush=True)
 until=time.monotonic()+300
 while preloader_present():
  need(time.monotonic()<until,'Старый порт MediaTek не отключился. Записи не было.')
  time.sleep(0.5)
 print('Порт свободен. Если GS700 завис, без кабеля удерживайте питание до выключения и отпустите.')
def read_files():
 return [(name+str(i//len(PARTS)+1)+'.img',size) for i,(name,_,size) in enumerate(PARTS*2)]
def complete_files(folder):
 log=folder/'read.log'
 if not log.is_file():return set()
 text=log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')
 result=set()
 for block in text.split('Readback inited...')[1:]:
  for name,size in read_files():
   p=folder/name
   if ('\\'+name+')' in block or '/'+name+')' in block) and f'100% of data readback to PC,({size} / {size})' in block and p.is_file() and p.stat().st_size==size:
    result.add(name)
 return result
def matching_backup(folder):
 done=complete_files(folder)
 if not all(n+'1.img' in done for n,_,_ in PARTS):return None
 for prev in sorted(Path('04-Backup/Readback').glob('*'),reverse=True):
  if prev==folder or not (prev/'read.log').is_file():continue
  if not confirmed('read',(prev/'read.log').read_text('utf8',errors='replace')):continue
  try:verify_copies(prev,quiet=True)
  except (SystemExit,OSError):continue
  if all(kit.digest(folder/(n+'1.img'))==kit.digest(prev/(n+'1.img')) for n,_,_ in PARTS):return prev
 return None
def check_readback(tag=None):
 base=Path('04-Backup/Readback')
 for folder in sorted(base.glob('*'),reverse=True):
  if tag is not None and recorded_tag(folder)!=tag:continue
  for src in [folder,*sorted(folder.glob('failed-*'),reverse=True)]:
   if not (src/'read.log').exists():continue
   if not complete_files(src):continue
   print(src,read_progress(src)[1])
   if src==folder and confirmed('read',(src/'read.log').read_bytes().replace(b'\x00',b'').decode('utf8','replace')):
    verify_copies(src)
    return src
   match=matching_backup(src)
   if match and (tag is None or recorded_tag(match)==tag):
    print('Все шесть завершённых образов совпали с двумя проверенными копиями каждого раздела в',match)
    return match
   print('Полного совпадения с предыдущей парой нет. Для новой копии выберите 1.')
 print('Завершённых копий не найдено.')
 return None
def read_progress(folder):
 total=done=0
 current=None
 for i,(name,_,size) in enumerate(PARTS*2):
  p=folder/(name+str(i//len(PARTS)+1)+'.img')
  try:amount=min(size,p.stat().st_size)
  except (FileNotFoundError,PermissionError):amount=0
  if current is None and amount<size:
   current=f'{i+1}/{len(PARTS)*2} {p.stem} {amount/1048576:.1f}/{size/1048576:g} МиБ'
  done+=amount
  total+=size
 pct=100*done//total
 label=current or '100% Завершение чтения'
 return done,f'{label} | {done/1048576:.1f}/{total/1048576:g} МиБ {pct}%'
def check_auto_job(data,folder):
 root=ET.fromstring(data)
 need([x.tag for x in root]==['general','commands'],'Invalid SPFT XML')
 need([x.tag for x in root.find('commands')]==['readback'],'Readback only')
 need(not any(x.get('enable')!='false' for x in root.iter('rom')),'Download not allowed')
 jobs=root.findall('./commands/readback/readback-list/readback-rom-item')
 need(len(jobs)==len(PARTS)*2,'Incomplete backup request')
 for i,(job,(name,offset,size)) in enumerate(zip(jobs,PARTS*2)):
  expected=folder/(name+str(i//len(PARTS)+1)+'.img')
  need(job.text==str(expected.resolve()) and not expected.exists() and not expected.is_symlink(),'Unexpected backup target')
  need(int(job.get('start-address'),0)==offset and int(job.get('readback-length'),0)==size
       and job.get('readback-enable')=='true' and job.get('part-id')=='8','Wrong readback region')
def check_auto_device(expected=None):
 need(state()=='Android','Загрузите обычный Android. / Boot normal Android.')
 identify('Android')
 tag=device_tag()
 need(expected is None or expected==tag,'GS700 changed')
 need(not preloader_present(),'Another MediaTek device is present')
 level=kit.sh('cat /sys/class/power_supply/battery/capacity')
 need(level.isdigit() and 25<=int(level)<=100 and kit.sh('cat /sys/class/power_supply/battery/status') in ('Charging','Full'),
      'Только чтение. Нужна зарядка USB и минимум 25%. / Read only. USB charging and 25% required.')
 return tag
def scan_ready(text):
 need(not re.search(r'USB port (?:detected|is obtained)|BROM connected|Readback Fail|Download ::Create|ERROR : S_',text,re.I),'SPFT not waiting for this tablet')
 return 'Readback ::Create' in text and 'Scanning USB port...' in text
def reboot_for_read(proc,log,tag):
 def ready():
  need(proc.poll() is None,'SP Flash Tool closed before ADB reboot')
  return scan_ready(log.read_bytes().replace(b'\0',b'').decode('utf8','replace'))
 until=time.monotonic()+18
 while not ready():
  need(time.monotonic()<until,'SPFT USB scan not confirmed. Android was not restarted.')
  time.sleep(0.1)
 check_auto_device(tag)
 need(ready(),'SPFT scan stopped')
 print('SP Flash Tool ищет USB. Одна перезагрузка Android. Кабель оставьте подключённым.',flush=True)
 try:
  result=sp.run([kit.ADB,'-s',kit.serial,'reboot'],stdin=sp.DEVNULL,timeout=8,capture_output=True)
  if result.returncode:
   print('ADB reboot:',result.returncode,result.stderr.decode('utf8','replace')[-250:])
 except sp.TimeoutExpired:
  print('ADB timeout. Проверяю подключение без повтора команды.')
def validate_auto_report(text):
 # SPFT 5.1804 omits percentages for 3 MiB PRO_INFO and 10 MiB PROTECT.
 # For a full run validate the final success AND all 12 physical ranges.
 # Partial readback retries still require independent 100% file markers.
 need(confirmed('read',text) and not re.search(r'WriteComm.*Err\(|Readback Fail|ERROR : S_|Download ::Create|DADownloadAll',text,re.I),
      'SP Flash Tool did not confirm readback')
 need(re.search(r'USB port detected: .*vid_0e8d&pid_2000',text,re.I) and 'executing Readback command' in text,
      'MediaTek PreLoader or readback not confirmed')
 blocks=text.split('Readback inited...')[1:]
 need(len(blocks)==len(PARTS)*2,'Wrong readback count')
 for i,((n,off,size),block) in enumerate(zip(PARTS*2,blocks)):
  name=n+str(i//len(PARTS)+1)+'.img'
  m=re.match(r'\s*storage\(2\), addr\((0x[0-9a-f]+)\), length\((0x[0-9a-f]+)\), file_path\(([^\r\n]+)\)',block,re.I)
  need(m and int(m[1],16)==off and int(m[2],16)==size and Path(m[3]).name==name,
       'Readback range mismatch '+name)
  if (n,off,size) not in EXTRA:
   need(f'100% of data readback to PC,({size} / {size})' in block,'Missing readback progress '+name)
  elif '% of data readback' in block:
   need(f'100% of data readback to PC,({size} / {size})' in block,'Incomplete readback '+name)
def verify_auto_files(folder):
 text=(folder/'read.log').read_bytes().replace(b'\x00',b'').decode('utf8','replace')
 validate_auto_report(text)
 verify_copies(folder)
def bound_backup(tag):
 for folder in sorted(Path('04-Backup/Readback').glob('*'),reverse=True):
  if recorded_tag(folder)!=tag or not (folder/'SHA256SUMS').is_file():continue
  verify_auto_files(folder)
  expected=''.join(kit.digest(folder/n)+'  '+n+'\n' for n,_ in read_files())
  need((folder/'SHA256SUMS').read_text('ascii')==expected,'Backup SHA-256 mismatch')
  return folder
 raise SystemExit('Сначала сделайте копии через пункт 6. / Run backup option 6 first.')
def check_recovery_job(data):
 root=ET.fromstring(data)
 need([x.tag for x in root]==['general','commands'],'Bad SPFT job')
 need([x.tag for x in root.find('commands')]==['download-only'] and
      [x.tag for x in root.find('commands/download-only')]==['da-download-all'],'Download Only required')
 need(len(root.findall('.//rom'))==1,'Only a single ROM allowed')
 img=root.find('./general/rom-list/rom')
 need(img is not None and img.attrib==dict(index='10',partition='RECOVERY',enable='true')
      and img.text==str(TWRP.resolve()),'Recovery only')
 need(root.findtext('./general/scatter')==str(SCATTER.resolve()) and
      root.findtext('./general/download-agent')==str(FT/'MTK_AllInOne_DA.bin'),'SPFT paths changed')
def flash_scan(text):
 need(not re.search(r'USB port (?:detected|is obtained)|BROM connected|Readback ::Create|ERROR : S_|Download Fail',text,re.I),'SPFT not ready')
 return 'Download Command::Create' in text and 'Scanning USB port...' in text
def await_flash_scan(proc,log,tag):
 until=time.monotonic()+18
 while True:
  need(proc.poll() is None,'SPFT closed before scan')
  if flash_scan(log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')):break
  need(time.monotonic()<until,'No USB scan. No reboot sent.')
  time.sleep(0.1)
 check_auto_device(tag)
 kit.power()
 need(proc.poll() is None and flash_scan(log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')),'SPFT no longer scanning')
def wait_after_read(serial,tag):
 print('Копии проверены. Оставьте USB подключённым. Жду штатный Android до 5 минут.',flush=True)
 deadline=time.monotonic()+300
 n=0
 last=''
 while time.monotonic()<deadline and n<150:
  mode=transition()
  if mode=='Android':
   need(kit.serial==serial and device_tag()==tag,'Device changed')
   return
  if mode in ('other','TWRP'):raise SystemExit('Unexpected device or recovery after readback. No write.')
  if mode=='Factory Mode' and last!=mode:
   print('Factory Mode. Не выбирайте Clear eMMC. Отсоедините USB, удерживайте питание до выключения, отпустите. Включите без кабеля.')
   print('Подключите USB только на рабочем столе или экране блокировки Android.',flush=True)
  elif mode=='unauthorized' and last!=mode:print('Разрешите отладку на планшете.')
  elif mode=='Android starting' and last!=mode:print('Жду завершения запуска Android.')
  elif mode is None and n>=20 and (last is not None or n%30==20):
   print('Если планшет выключен, выньте USB, включите только питанием и подключите после загрузки Android.',flush=True)
  last=mode
  n+=1
  time.sleep(2)
 raise SystemExit('Android не вернулся после чтения. Запись не начата. Копии сохранены для пункта 7.')

def first_install():
 step(3,'PreLoader • Readback → TWRP')
 serial,tag=kit.serial,device_tag()
 kit.power()
 print('Сохраните работу в Android. Мастер прочитает шесть разделов дважды, проверит копии и заменит только RECOVERY.')
 print('Кабель оставьте подключённым. Не нажимайте кнопки. Дождитесь сообщения мастера.')
 if input('Для резервной копии и установки TWRP введите TWRP. 0 — выход > ').strip()!='TWRP':
  raise Cancelled('Отменено.')
 check_auto_device(tag)
 need(kit.serial==serial,'Device changed')
 kit.power()
 folder=read_verified_backup(tag)
 wait_after_read(serial,tag)
 return auto_twrp(verified=(serial,tag,folder))


def auto_twrp(verified=None):
 step(3,'TWRP / PreLoader')
 tag=check_auto_device()
 serial=kit.serial
 kit.power()
 backup=bound_backup(tag)
 if verified is not None:
  need(verified==(serial,tag,backup),'Backup or device changed after readback')
  print('Планшет и копии проверены. Запись только RECOVERY. Не отключайте USB.',flush=True)
 else:
  print('Только RECOVERY. Один GS700. Не подключайте другие устройства MediaTek.')
  print('Оставьте USB подключённым до сигнала об успешной записи RECOVERY. После сигнала сразу выньте кабель.')
  if input('TWRP > ').strip()!='TWRP':raise Cancelled('Отменено.')
 need(bound_backup(tag)==backup,'Backups changed')
 kit.verify()
 validate_scatter(SCATTER.read_text())
 need(kit.digest(TWRP)==TW,'TWRP checksum changed')
 need(not re.search(rb'flash_tool\.exe',sp.check_output(['tasklist.exe','/FI','IMAGENAME eq flash_tool.exe','/NH']),re.I),'SPFT already running')
 check_auto_device(tag)
 kit.power()
 folder=Path('04-Backup/Recovery')/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
 folder.mkdir(parents=True)
 job=(folder/'download.xml').resolve()
 data=xml('download',folder)
 check_recovery_job(data)
 job.write_bytes(data)
 log=job.with_suffix('.log')
 print('SP Flash Tool • Download Only • RECOVERY',log,flush=True)
 with log.open('xb') as out:
  proc=sp.Popen([str(FT/'flash_tool.exe'),'-i',str(job),'-r'],cwd=FT,stdout=out,stderr=sp.STDOUT)
  try:await_flash_scan(proc,log,tag)
  except BaseException:
   # Never kill a transfer. Cancel only while still waiting for a port.
   status=log.read_bytes().replace(b'\x00',b'')
   if proc.poll() is None and b'Scanning USB port...' in status and b'USB port is obtained' not in status and b'USB port detected' not in status and not preloader_present():
    proc.terminate()
   proc.wait()
   raise
  print('SP Flash Tool ищет USB. Одна перезагрузка Android. Кабель оставьте подключённым.',flush=True)
  try:
   result=sp.run([kit.ADB,'-s',serial,'reboot'],stdin=sp.DEVNULL,timeout=8,capture_output=True)
   if result.returncode:print('ADB reboot:',result.returncode,result.stderr.decode('utf8','replace')[-250:])
  except (sp.TimeoutExpired,OSError) as exc:print('ADB reboot:',exc)
  seen=set()
  while proc.poll() is None:
   text=log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')
   for marker in ('USB port detected:', 'DA Connected', '50% of image data','100% of image data'):
    if marker in text and marker not in seen:
     seen.add(marker)
     print(marker,' / Не отключайте USB. Keep connected.',flush=True)
   try:proc.wait(0.3)
   except sp.TimeoutExpired:pass
 text=log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')
 need(proc.returncode==0 and confirmed('download',text) and re.search(r'USB port detected: .*vid_0e8d&pid_2000',text,re.I)
      and '100% of image data' in text and not re.search(r'WriteComm.*Err\(|DOWNLOAD FAILED|ERROR : S_|Download Fail',text,re.I),
      'RECOVERY: результат не подтверждён. Не повторяйте запись. / Do not retry. '+str(log))
 if verified is None:recovery_written()
 else:print('Запись RECOVERY завершена. Оставьте USB подключённым. Жду Android или TWRP.',flush=True)
 need(wait_recovery(True,serial,after_flash=tag),'TWRP not started. Do not repeat flashing.')
 need(state()=='TWRP' and kit.serial==serial and device_tag()==tag,'Device changed')
 return twrp()

def auto_backup():
 global stage
 stage='USB Readback'
 tag=check_auto_device()
 print('Только чтение. Две копии шести разделов, 120 МиБ. Оставьте подключённым только GS700.')
 print('После чтения планшет может остаться выключенным или войти в Factory Mode. Не выбирайте Clear eMMC.')
 answer=input('Введите READ для перезагрузки и чтения без отключения USB. 0 — выход > ').strip()
 if answer!='READ':raise Cancelled('Отменено.')
 read_verified_backup(tag)
 print('Проверено 12 файлов. Запись разделов не выполнялась. Можно отключить кабель.',flush=True)
 print('Если видна зарядка, включите без кабеля только кнопкой питания. В Factory Mode удерживайте питание до выключения.')

def read_verified_backup(tag):
 check_auto_device(tag)
 folder=Path('04-Backup/Readback')/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
 folder.mkdir(parents=True)
 print('Readback:',folder,flush=True)
 need(read_attempt(folder,1,tag),'Чтение не подтверждено. / Readback failed. '+str(folder/'read.log'))
 verify_auto_files(folder)
 (folder/'SHA256SUMS').write_text(''.join(kit.digest(folder/n)+'  '+n+'\n' for n,_ in read_files()),'ascii')
 (folder/'device.sha256').write_text(tag,encoding='ascii')
 return folder

def read_attempt(folder,attempt,tag=None):
 job=(folder/'read.xml').resolve()
 data=xml('read',folder)
 commands=ET.fromstring(data).find('commands')
 need(commands is not None and [c.tag for c in commands]==['readback'],'Разрешено только чтение.')
 need(commands.find('.//readback-rom-item') is not None,'Нет заданий для чтения.')
 if tag:check_auto_job(data,folder)
 initial=read_progress(folder)[0]
 job.write_bytes(data)
 log=job.with_suffix('.log')
 if tag:print('Запускаю SP Flash Tool, режим Readback. Жду начала поиска USB.',flush=True)
 else:print(f'Чтение {attempt}/{READ_TRIES}. Подключите выключенный GS700 без нажатия кнопок.')
 print('До завершения чтения или сообщения об остановке не отключайте кабель.')
 stalled=False
 with log.open('wb') as out:
  proc=sp.Popen([str(FT/'flash_tool.exe'),'-i',str(job),'-r'],cwd=FT,stdout=out,stderr=sp.STDOUT)
  if tag:
   try:reboot_for_read(proc,log,tag)
   except BaseException:
    if proc.poll() is None:
     proc.terminate()
     proc.wait(timeout=12)
    raise
  changed=time.monotonic()
  previous=initial
  connected=False
  while proc.poll() is None:
   done,label=read_progress(folder)
   now=time.monotonic()
   if done>previous:
    changed=now
    previous=done
   idle=int(now-changed)
   if not connected and (done>initial or preloader_present()):
    connected=True
    if tag:print('\nMediaTek USB обнаружен. Идёт чтение.',flush=True)
    changed=now
    idle=0
   limit=45 if connected else (35 if tag else 120)
   note=f' | пауза {idle} с' if done and idle>=3 else ''
   if done==initial:note=(' | Связь ' if connected else ' | Жду USB ')+str(idle)+' с'
   print(('\r'+label+note).ljust(77),end='',flush=True)
   if idle>=limit and proc.poll() is None and read_progress(folder)[0]==done:
    proc.terminate()
    proc.wait(timeout=15)
    stalled=True
    print(f'\nЧтение остановлено после {idle} с без прогресса.')
    break
   try:proc.wait(timeout=0.5)
   except sp.TimeoutExpired:pass
 print('\r'+read_progress(folder)[1].ljust(76))
 text=log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')
 return not stalled and proc.returncode==0 and confirmed('read',text) and not re.search(r'WriteComm.*Err\(|Readback Fail|ERROR : S_',text,re.I)
def read_backups(folder):
 print('Readback x2 • Boot, Recovery, NVRAM, PRO_INFO, PROTECT_F, PROTECT_S')
 retained=set()
 for attempt in range(1,READ_TRIES+1):
  need(state() is None,'Отключите устройство ADB. Для чтения нужен выключенный GS700.')
  need({n for n,_ in read_files() if (folder/n).exists()}==retained,'В папке обнаружены посторонние копии.')
  if read_attempt(folder,attempt):
   verify_copies(folder)
   return
  finished=retained | complete_files(folder)
  if len(finished)==len(PARTS)*2:finished=set()
  retained=finished
  saved=folder/f'failed-{attempt}'
  saved.mkdir()
  for name in ['read.log','read.xml']+[n+str(i)+'.img' for n,_,_ in PARTS for i in [1,2]]:
   p=folder/name
   if p.exists():
    if name in finished:shutil.copyfile(p,saved/name)
    else:p.rename(saved/name)
  print('Чтение не подтверждено. Файлы попытки сохранены в',saved)
  if attempt<READ_TRIES:
   print('Сохранено в текущем сеансе:',read_progress(folder)[1])
   print('Частичный файл будет считан заново. Полные копии повторно не читаются.')
   wait_disconnect()
 raise SystemExit('Три попытки чтения не удались. Запись запрещена. Проверьте кабель и USB-порт.')
def verify_copies(folder,quiet=False):
 for n,_,sz in PARTS:
  p,q=[folder/(n+str(i)+'.img') for i in [1,2]]
  need(p.is_file() and q.is_file() and p.stat().st_size==q.stat().st_size==sz and kit.digest(p)==kit.digest(q),'Не подтверждены две копии '+n+'. Запись отменена.')
 need(kit.digest(folder/'boot1.img')==STOCK,'Boot отличается от штатного. Запись отменена.')
 need(kit.digest(folder/'recovery1.img')==STOCK_RECOVERY,'Неизвестный Recovery. Проверьте копии, запись запрещена.')
 if not quiet:print('Копии совпадают. Сохранены в',folder)
def spft(action,folder):
 if action=='read':return read_backups(folder)
 need(action=='download','Неизвестная операция.')
 need(state() is None,'Отключите кабель перед запуском SP Flash Tool.')
 need(not preloader_present(),'Unplug the previous MediaTek connection before flashing.')
 need(kit.digest(TWRP)==TW,'TWRP checksum changed')
 validate_scatter(SCATTER.read_text())
 job=(folder/(action+'.xml')).resolve()
 job.write_bytes(xml(action,folder))
 print('SP Flash Tool •', 'Только запись RECOVERY' if action=='download' else 'Только чтение Boot, Recovery и NVRAM')
 print('Сейчас подключите по USB ВЫКЛЮЧЕННЫЙ GS700. Не нажимайте питание.')
 print('Пока идёт обмен, не трогайте кабель и не закрывайте окно.')
 log=job.with_suffix('.log')
 with log.open('wb') as out:
  proc=sp.Popen([str(FT/'flash_tool.exe'),'-i',str(job),'-r'],cwd=FT,stdout=out,stderr=sp.STDOUT)
  start=time.monotonic()
  while proc.poll() is None:
   try:proc.wait(3)
   except sp.TimeoutExpired:
    elapsed=int(time.monotonic()-start)
    print('Запись RECOVERY, %d с. Не отключайте USB.'%elapsed,end='\r',flush=True)
    if elapsed>=120 and elapsed<124:print('\nЗадержка. Не отключайте USB во время записи. Журнал:',log)
 print()
 data=log.read_bytes().replace(b'\x00',b'').decode('utf8','replace')
 print('Код возврата SP Flash Tool:',proc.returncode,'  Журнал:',log)
 if proc.returncode or not confirmed(action,data) or re.search('WriteComm.*Err\\(|DOWNLOAD FAILED|ERROR : S_|Download Fail',data,re.I):
  print('Операция не подтверждена. Не переходите к установке Debian.')
  if input('Для ручного режима введите M, для выхода Enter: ').strip().upper()=='M':open_manual()
  raise SystemExit('После успешной записи войдите в TWRP и запустите Install-GS700-Linux.cmd.')
def flash_twrp(mode,read):
 step(3,'Подготовка TWRP')
 need(not re.search(r'flash_tool\.exe',sp.check_output(['tasklist.exe','/FI','IMAGENAME eq flash_tool.exe','/NH']).decode(errors='ignore'),re.I),'Сначала закройте предыдущий SP Flash Tool после завершения его операции.')
 print('Подключите только GS700 напрямую к USB-порту с помощью кабеля для передачи данных.')
 folder=Path('04-Backup/Readback')/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
 need(mode=='Android','Подключите GS700 с запущенным Android для проверки совместимости.')
 identify(mode)
 kit.power()
 tag=device_tag()
 if not read:
  backup=check_readback(tag)
  need(backup is not None,'Нет проверенных резервных копий. Выберите пункт 1.')
  enter('Убедитесь, что копии принадлежат именно этому GS700. Далее — выключение для установки TWRP.')
 stop_android(tag)
 folder.mkdir(parents=True)
 if read:
  (folder/'device.sha256').write_text(tag,encoding='ascii')
  spft('read',folder)
  backup=folder
  enter('Отключите USB и убедитесь, что планшет выключен.')
 print('Запись затронет только Recovery. Прежний образ будет заменён.')
 print('Оставьте USB подключённым до сигнала об успешной записи RECOVERY. После сигнала сразу выньте кабель.')
 need(input('Если резервная копия сохранена, введите TWRP: ').strip()=='TWRP','Запись отменена.')
 need(recorded_tag(backup)==tag,'Backup device ID mismatch')
 verify_copies(backup,quiet=True)
 spft('download',folder)
 recovery_written()
 enter('Когда увидите обычный Android и подключите USB, нажмите Enter для перехода в TWRP.')
def wait_recovery(confirmed_by_user=False,expected=None,after_flash=None):
 cold_boot=False
 sent=False
 last=''
 for i in range(150):
  mode=transition()
  if mode=='TWRP':
   need(not expected or expected==kit.serial,'Серийный номер в TWRP изменился. Проверьте подключение.')
   return True
  if after_flash and not sent:
   if mode=='Factory Mode':
    if not cold_boot:print('Factory Mode после записи. Не выбирайте Clear eMMC. Выньте USB, удерживайте питание до выключения и отпустите. Включите без кабеля только питанием. Когда Android загрузится, подключите USB. Мастер продолжит сам.')
    cold_boot=True
    time.sleep(2)
    continue
   if mode is None and not cold_boot and i==20:
    print('Если планшет выключен, выньте USB, включите только питанием и подключите после загрузки Android.')
  if mode=='Factory Mode':
   factory_message()
   return False
  elif mode=='Android' and not sent:
   identify(mode)
   serial=kit.serial
   need(not expected or serial==expected,'Подключён другой планшет. Переход отменён.')
   if confirmed_by_user:time.sleep(3)
   else:enter('Убедитесь, что виден рабочий стол или экран блокировки Android. Отпустите кнопки. Enter для перехода в TWRP.')
   current=transition()
   if current=='Factory Mode':
    factory_message()
    return False
   need(current=='Android' and kit.serial==serial,'Подключение изменилось. Переход отменён.')
   identify(current)
   if after_flash:need(device_tag()==after_flash,'Device changed')
   print('Отправляю одну команду перехода в TWRP. Не нажимайте кнопки.')
   expected=serial
   sent=True
   try:sp.run([kit.ADB,'-s',kit.serial,'reboot','recovery'],stdin=sp.DEVNULL,timeout=12,check=True)
   except (sp.TimeoutExpired,sp.CalledProcessError):print('Проверяю, какой режим выбрал планшет.')
   time.sleep(6)
  elif mode=='unauthorized' and last!=mode:print('Разрешите отладку на планшете.')
  elif mode=='Android starting' and last!=mode:print('Жду завершения запуска Android.')
  elif not sent and (mode!=last or i%20==0):print('Жду подключения после загрузки Android. Разрешите отладку по USB.')
  elif mode!=last or i%20==0:print('Жду TWRP. Кабель должен быть подключён. Не нажимайте кнопки громкости.')
  last=mode
  time.sleep(2)
 raise SystemExit('TWRP не появился. Проверьте драйвер, кабель и режим на экране. Не прошивайте повторно без проверки.')
def mounts():
 text=kit.sh('cat /proc/mounts')
 if ' /data ' not in text:kit.sh('mount /data')
 need('/dev/block/mmcblk0p7 /data ext4 rw,' in kit.sh('cat /proc/mounts'),'В TWRP откройте Mount и подключите Data на запись. Повторите Install-GS700-Linux.cmd.')
 kit.sh('test -d /data/local && test -d /data/nvram')
 for row in kit.sh('cat /proc/self/mountinfo').splitlines():
  col=row.split()
  if len(col)<6 or col[2]!='179:97':continue
  if col[4]=='/tmp/gs12/card':continue
  need(col[4] in ('/external_sd','/sdcard','/sdcard1','/external_sdcard','/micro_sd'),'Снимите отметку Micro SD в TWRP и повторите Install-GS700-Linux.cmd.')
  kit.sh('umount '+col[4])
def recovery_written():
 print('\a',end='')
 print('RECOVERY записан. ОТКЛЮЧИТЕ USB СЕЙЧАС.',flush=True)
 print('Дождитесь выключения экрана. Включите без кабеля только питанием. Не нажимайте громкость.')
 print('Подключите USB только на рабочем столе или экране блокировки Android.',flush=True)

# The TWRP init.rc handles sys.powerctl. Never request a reboot into Android
# with the USB cable attached. This worker exists only in the recovery session.
USB_STATE='/sys/class/android_usb/android0/state'
USB_ONLINE='/sys/class/power_supply/usb/online'
OFFLINE_SHUTDOWN="""i=0
while [ "$i" -lt 60 ]; do
 sleep 1
 i=$((i+1))
 if [ "$(cat /sys/class/power_supply/usb/online)" = 0 ] && [ "$(cat /sys/class/android_usb/android0/state)" = DISCONNECTED ]; then
  sleep 2
  [ "$(cat /sys/class/power_supply/usb/online)" = 0 ] && [ "$(cat /sys/class/android_usb/android0/state)" = DISCONNECTED ] || exit 1
  sync && setprop sys.powerctl shutdown
  exit $?
 fi
done
exit 1"""
def arm_shutdown():
 import shlex
 try:
  if kit.sh('cat '+USB_STATE)!='CONFIGURED' or kit.sh('cat '+USB_ONLINE)!='1':return False
  kit.sh('which setprop && which nohup && which setsid && grep -q "^on property:sys.powerctl=" /init.rc')
  kit.sh('nohup setsid sh -c '+shlex.quote(OFFLINE_SHUTDOWN)+' </dev/null >/dev/null 2>&1 & pid=$!; sleep 1; kill -0 "$pid"')
  return True
 except (OSError,SystemExit,sp.SubprocessError):
  return False

def mounted_fat():
 return any(row.partition(' ')[0] in ('/dev/block/vold/179:97','/dev/block/mmcblk1p1') and
               len(row.split())>=3 and row.split()[2]=='vfat' for row in kit.sh('cat /proc/mounts').splitlines())
def verify_android(serial,tag,cid=None):
 last=None
 for _ in range(150):
  mode=transition()
  if mode=='Android':
   need(kit.serial==serial and device_tag()==tag,'Device changed')
   identify('Android')
   if cid:
    need(kit.sh('cat /sys/class/block/mmcblk1/device/cid')==cid,'SD changed')
    if not mounted_fat():
     time.sleep(2)
     continue
    print('microSD FAT32 подключена.')
   print('Откат проверен. Штатный Android загружен, режим 0.')
   return
  if mode=='Factory Mode' and last!=mode:
   print('Factory Mode. Не выбирайте Clear eMMC. Отсоедините USB, удерживайте питание до выключения, отпустите. Включите без кабеля.')
  if mode=='unauthorized' and last!=mode:print('Разрешите отладку на планшете.')
  last=mode
  time.sleep(2)
 raise SystemExit('Запись завершена. Загрузка Android или подключение карты не подтверждены. Проверьте USB через пункт 2. Не повторяйте прошивку.')

def finish_restore(serial,tag,cid=None):
 need(state()=='TWRP' and kit.serial==serial and device_tag()==tag,'Device changed')
 kit.sh('rm -f '+kit.tmp)
 kit.sh('sync')
 print('Откат записан и проверен. Подготовка к выключению.')
 armed=arm_shutdown()
 print('\a',end='')
 print('ОТКЛЮЧИТЕ USB СЕЙЧАС. Оставьте кабель отключённым до загрузки Android.',flush=True)
 if armed:print('Планшет должен выключиться после отключения USB. Подождите 10 секунд.')
 print('Если TWRP остаётся на экране, выберите Reboot → Power Off. Не устанавливайте дополнительные приложения.')
 print('После выключения включите только питанием. Подключите USB после загрузки Android. Ожидание до 5 минут.',flush=True)
 verify_android(serial,tag,cid)


def release_install_adb():
 # The bundled ADB server can claim WinUSB on the next boot. Never interrupt a listed device.
 try:
  time.sleep(2)
  flags=dict(stdin=sp.DEVNULL,stderr=sp.DEVNULL,timeout=6)
  rows=sp.check_output([kit.ADB,'devices'],**flags).strip()
  if rows==b'List of devices attached':
   sp.run([kit.ADB,'kill-server'],stdout=sp.DEVNULL,check=True,**flags)
 except (OSError,sp.SubprocessError):
  print('Если USB занят, закройте другие программы ADB после их завершения.')

def boot_done():
 print('Образ проверен чтением. Перезагружаю планшет.')
 kit.sh('rm -f '+kit.tmp)
 kit.sh('sync')
 kit.adb('reboot')
STOCK_RECOVERY='4e99273f41cfe8e67696ea6e9010b96b5d0052dadffc610a97765590c57fa65a'
def stock_pair():
 for folder in sorted(Path('04-Backup/Readback').glob('*'),reverse=True):
  if all((folder/f'{n}{i}.img').is_file() and kit.digest(folder/f'{n}{i}.img')==h for n,h in [('boot',STOCK),('recovery',STOCK_RECOVERY)] for i in [1,2]):
   return folder
 raise SystemExit('Нет двух проверенных копий штатных Boot и Recovery GS700 в Readback.')
def full_restore(current):
 pair=stock_pair()
 need(current in (STOCK,kit.digest(BOOT)),'Неизвестный Boot. Откат отменён.')
 serial,tag=kit.serial,device_tag()
 mounts()
 cid=kit.sh('cat /sys/class/block/mmcblk1/device/cid')
 need(re.fullmatch('[a-f0-9]{32}',cid) and kit.sh('cat /data/local/gsdeb12.cid')==cid,'Нужна привязанная карта GSDeb.')
 start,size=win_card.geometry(sp.check_output([kit.ADB,'-s',kit.serial,'exec-out','dd if=/dev/block/mmcblk1 bs=512 count=1 2>/dev/null'],timeout=20))
 need(str(start)==kit.sh('cat /sys/class/block/mmcblk1p1/start') and str(size)==kit.sh('cat /sys/class/block/mmcblk1p1/size'),'Разметка microSD изменилась.')
 guard=f'test "$(cat /sys/class/block/mmcblk1/device/cid)" = {cid} && test "$(cat /sys/class/block/mmcblk1/device/type)" = SD && test "$(cat /sys/class/block/mmcblk1p1/dev)" = 179:97 && test -b /dev/block/mmcblk1p1 && ! grep -q " 179:97 " /proc/self/mountinfo'
 kit.sh(guard+' && which mkfs.fat && which fsck.fat && test ! -L /data/local/gsdeb12.cid')
 print('Полный откат. Верну Boot и Recovery из',pair)
 print('microSD',kit.sh('cat /sys/class/block/mmcblk1/device/name'),kit.sh('cat /sys/class/block/mmcblk1/device/serial'),cid)
 print('Будут удалены Linux и ВСЕ файлы microSD %.2f ГиБ, CID ...%s. Карта станет FAT32. Данные Android сохранятся.'%(size/2097152,cid[-8:]))
 need(input('Для полного отката и очистки карты введите STOCK-FAT32 > ').strip()=='STOCK-FAT32','Отмена')
 need(state()=='TWRP' and kit.folder.name==kit.serial==serial and device_tag()==tag,'Изменилось подключение.')
 identify('TWRP')
 need(kit.readpart('boot')==current and kit.readpart('recovery')==TW,'Разделы изменились.')
 if current!=STOCK:kit.flash('boot',pair/'boot1.img','RESTORE')
 need(kit.readpart('boot')==STOCK,'Остановлено до форматирования. Проверьте Boot.')
 kit.power()
 kit.sh(guard+f' && mkfs.fat -F 32 -s 64 -h {start} /dev/block/mmcblk1p1 && sync && fsck.fat -n /dev/block/mmcblk1p1')
 kit.sh(guard+' && mkdir -p /tmp/gs-fat-check && mount -t vfat -o ro /dev/block/mmcblk1p1 /tmp/gs-fat-check && umount /tmp/gs-fat-check')
 need(kit.sh('cat /data/local/gsdeb12.cid')==cid,'Привязка изменилась.')
 need(kit.digest(pair/'recovery1.img')==STOCK_RECOVERY,'Образ изменился.')
 kit.flash('recovery',pair/'recovery1.img','STOCK-RECOVERY')
 need(kit.readpart('recovery')==STOCK_RECOVERY and kit.readpart('boot')==STOCK,'Проверьте разделы в TWRP.')
 kit.sh('rm /data/local/gsdeb12.cid && sync')
 finish_restore(serial,tag,cid)
def prepare_install_card(resume):
 # READY lives only in this recovery session. Use the same validation as menu 8.
 if not resume:
  status=kit.sh('if test -f /tmp/gs12/status; then cat /tmp/gs12/status; else echo NONE; fi')
  if status=='READY':
   resume=True
   print('В этом сеансе TWRP карта уже подготовлена. Проверка без форматирования и повторной передачи.')
  else:
   print('Форматирование начнётся только после ввода ERASE-SD.')
 return win_card.prepare(kit.adb,kit.sh,kit.digest,kit.serial,resume=resume)
def twrp(restore=False,resume=False,full=False):
 identify('TWRP')
 step(4,'Проверка TWRP и резервной копии')
 kit.folder=Path('04-Backup/backup')/kit.serial
 kit.folder.mkdir(parents=True,exist_ok=True)
 kit.tmp='/tmp/gsdeb-'+os.urandom(8).hex()
 kit.work=kit.folder/'readback.tmp'
 try:
  need(kit.readpart('recovery')==TW,'TWRP не совпадает. Оставайтесь в Recovery, проверьте журнал. Карта не изменена.')
  print('TWRP совпадает с образом комплекта.')
  current=kit.readpart('boot')
  kit.power()
  if full:return full_restore(current)
  old=kit.folder/'boot.img'
  if restore or current==kit.digest(BOOT):
   need(current==kit.digest(BOOT),'В Boot нет этой сборки GSDeb. Откат не выполнялся.')
   need(old.is_file() and kit.digest(old)==STOCK,'Нет проверенной копии Boot в '+str(kit.folder))
   if restore:
    print('Будет восстановлен Boot Android. TWRP и microSD сохранятся.')
    serial,tag=kit.serial,device_tag()
    kit.flash('boot',old,'RESTORE')
    finish_restore(serial,tag)
    return
   raise SystemExit('GSDeb уже записан. Для чистой установки сначала верните Android через пункт 4. Карта не изменена.')
  need(current==STOCK,'Неизвестный Boot. Ничего не перезаписываю.')
  need(kit.backup('boot')==STOCK and kit.backup('recovery')==TW,'Ошибка проверки копий.')
  print('Копии Boot и TWRP проверены:',kit.folder)
  step(5,'Подготовка microSD и перенос Debian')
  mounts()
  print('USB-терминал root будет привязан к текущему профилю Windows. Храните его ключ в секрете.')
  selected=prepare_install_card(resume)
  step(6,'Установка GSDeb 12 в Boot')
  cid=kit.check_card()
  need(selected==cid,'Карта была заменена. Запись запрещена.')
  kit.power()
  need(kit.readpart('boot')==STOCK,'Boot изменился. Запись отменена.')
  print('Подготовка Boot GSDeb. Запись начнётся только после подтверждения. Не отключайте кабель.')
  kit.sh(f'test ! -d /data/local/gsdeb12.cid && test ! -L /data/local/gsdeb12.cid && (test ! -e /data/local/gsdeb12.cid || grep -qx {cid} /data/local/gsdeb12.cid) && echo {cid} >/data/local/gsdeb12.cid && sync')
  need(kit.sh('cat /data/local/gsdeb12.cid')==cid,'Ошибка привязки карты.')
  kit.flash('boot',BOOT,'GSDEB12',cid=cid)
  boot_done()
  release_install_adb()
  step(7,'Первый запуск')
  print('Для входа по USB после загрузки Debian запустите gs700.cmd из папки комплекта.')
  print('Оставьте microSD внутри. Дождитесь Xfce и мастера на экране планшета.\nЗапуск Debian нужно проверить визуально. В этой сборке ADB не запускается.')
  print('Swipe up. Create a user and password. / Смахните вверх, создайте пользователя и пароль.')
 finally:
  kit.work.unlink(missing_ok=True)

def run_once():
 handle=ctypes.windll.kernel32.CreateMutexW
 handle.restype=ctypes.c_void_p
 mutex=handle(None,False,'Local\\GSDeb12_GS700_Wizard')
 need(mutex and ctypes.windll.kernel32.GetLastError()!=183,'Другое окно Install-GS700-Linux.cmd уже открыто.')
 main()
def main():
 print('GSDeb 12  •  GS700  •  120003')
 print('Храните папку 04-Backup отдельно. Она нужна для возврата на Android.')
 checkfiles()
 step(2,'Подключение по USB')
 if sys.argv[1:]==['--auto-read']:return auto_backup()
 if sys.argv[1:]==['--auto-twrp']:return auto_twrp()
 if sys.argv[1:]==['--check-boot']:
  need(state()=='TWRP','Для проверки Boot нужен TWRP.')
  identify('TWRP')
  kit.tmp='/tmp/gsdeb-'+os.urandom(8).hex()
  before=kit.readpart('boot')
  need(kit.readpart('recovery')==TW,'TWRP отличается от комплекта.')
  need(before in (STOCK,kit.digest(BOOT)),'Неизвестный Boot. Ничего не записано.')
  print('Boot:', 'Android' if before==STOCK else 'GSDeb',before)
  try:
   kit.stage_image('boot',BOOT)
   print('Передача образа Boot в ОЗУ проверена по SHA-256.')
  finally:kit.sh('rm -f '+kit.tmp)
  need(kit.readpart('boot')==before,'Повторное чтение отличается.')
  print('Boot и TWRP проверены. Запись разделов не выполнялась.')
  return
 diagnostic=sys.argv[1:] in (['--check'],['--check-read'])
 if sys.argv[1:]==['--check-read']:
  print('Порт MediaTek:', 'занят' if preloader_present() else 'свободен')
  check_readback()
 while True:
  mode=transition()
  if mode in ('Android','TWRP'):identify(mode)
  else:print('Статус ADB:',mode or 'нет подключения')
  if mode=='Factory Mode':
   factory_message()
   return
  if mode=='Android starting' and not diagnostic:
   print('Android ещё запускается. Ожидаю готовности...')
   time.sleep(3)
   continue
  if diagnostic:
   need(mode in ('Android','TWRP'),'Нет готового подключения к GS700.')
   if mode=='Android':
    print('Android boot_completed=1, boot_mode=0')
    if mounted_fat():print('microSD • FAT / vfat • OK')
   print('Проверка завершена. Планшет и карта не изменены.')
   return
  if globals().get('restore_only'):
   need(mode=='TWRP','TWRP required')
   answer=input('4 — Boot | 9 — Boot + Recovery + FAT32 | 0 — Exit > ').strip()
   if answer=='4':return twrp(True)
   if answer=='9':return twrp(full=True)
   return
  if mode=='TWRP':
   step(3,'Планшет уже в TWRP')
   print('1  Установить Debian или продолжить с готовой карты в этом сеансе TWRP\n8  Продолжить прерванную передачу в этом сеансе TWRP без форматирования\n4  Вернуть Boot Android\n9  Полный откат GS700 после установки. Штатные Boot и Recovery, очистка microSD в FAT32\n0  Выйти')
   answer=input('Выбор > ').strip()
   if answer=='9':return twrp(full=True)
   if answer in ('1','4','8'):return twrp(answer=='4',answer=='8')
   return
  if mode=='unauthorized':
   enter('Разблокируйте GS700 и разрешите отладку по USB.')
   continue
  if mode=='other':raise SystemExit('Отключите постороннее устройство или загрузите GS700 в TWRP.')
  print('1  Первая установка. Автоматически выполнить пункты 6 и 7 через PreLoader')
  print('2  Повторить только запись TWRP, если копии уже сохранены')
  print('3  TWRP уже установлен. Войти и начать новую установку GSDeb')
  print('4  Откат из TWRP на Android, если установлен GSDeb')
  print('5  Открыть установку драйверов и справку USB')
  print('6  Инструкция SP Flash Tool / Manual')
  print('7  Обновить подключение    0  Выход')
  answer=input('Выбор > ').strip()
  if answer=='0':return
  if answer=='5':
   from runner import drivers
   drivers()
   continue
  if answer=='6':open_manual();return
  if answer=='7':
   if mode=='offline':kit.adb('reconnect','offline')
   time.sleep(1)
   continue
  if answer not in ('1','2','3','4'):continue
  expected=kit.serial if mode=='Android' else None
  if answer in ('1','2'):
   if mode!='Android':
    print('Для начала загрузите штатный Android и разрешите отладку по USB.')
    continue
   if answer=='1':return first_install()
   flash_twrp(mode,False)
  else:
   step(3,'Переход в TWRP')
   if mode!='Android':print('Подключите GS700. Для Android включите питание без громкости. Для Debian выберите переход в TWRP в меню питания.')
  if not wait_recovery(answer in ('1','2'),expected):return
  return twrp(answer=='4')
if __name__=='__main__':
 try:run_once()
 except (Exception,SystemExit,KeyboardInterrupt) as exc:
  why=str(exc) or 'Операция прервана.'
  msg='\nОстановлено на этапе '+stage+'. '+kit.operation+'\n'+why+'\n'+kit.stop_info()
  if stage.startswith('5/') and not kit.writing:msg+='\nЕсли прервалась передача архива по USB, в этом же сеансе TWRP используйте пункт 8.'
  print(msg)
  try:
   path=Path('04-Backup/logs')/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f.txt')
   path.parent.mkdir(parents=True,exist_ok=True)
   path.write_text(msg+'\n',encoding='utf-8-sig')
   print('Журнал:',path)
  except OSError:pass
  sys.exit(1)
