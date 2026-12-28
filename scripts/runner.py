"""Single Windows entry point for GS700. Offline by default."""
import builtins,ctypes,datetime,hashlib,json,sys,os,re,subprocess as sp,shutil,tempfile,platform
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
sys.modules.setdefault('runner',sys.modules[__name__])
import wizard as w
from dry import exercise,require,check_space
VERSION=w.VERSION
en=False
def tr(ru,english):return english if en else ru
class Output:
 def __init__(self,stream,log):
  self.stream=stream;self.log=log
  self.lex=json.loads(Path('scripts/en.json').read_text('utf8'))
  self.pat=re.compile('|'.join(re.escape(s) for s in sorted(self.lex,key=len,reverse=True)))
 def write(self,text):
  text=text.replace(str(ROOT)+os.sep,'').replace(ROOT.as_posix()+'/','')
  if en and re.search('[а-яА-Я]',text) and not re.search(r'[a-zA-Z]:[\\/]',text):
   text=re.sub(r'Будут удалены Linux и ВСЕ файлы microSD (.*?) ГиБ, CID (.*?)\. Карта станет FAT32. Данные Android сохранятся.',r'Erase Linux and ALL card files. FAT32, \1 GiB, CID \2. Android data stays.',text)
   text=re.sub(r'Запись RECOVERY, ([0-9]+) с\. Не отключайте USB\.',r'RECOVERY write, \1 s. Do not disconnect.',text)
   text=self.pat.sub(lambda m:m[0] if m[0]==' с' and not text[:m.start()].endswith(tuple('0123456789')) else ' '+self.lex[m[0]]+' ',text)
   text=re.sub(r'Будут удалены Linux и ВСЕ файлы microSD (.*?) ГиБ, CID (.*?)\. Карта станет FAT32. Данные Android сохранятся.',r'Erase Linux and ALL card files. FAT32, \1 GiB, CID \2. Android data stays.',text)
   text=re.sub('Запись RECOVERY, ([0-9]+) s\\. Не отключайте USB\\.','RECOVERY write, \\1 s. Do not disconnect.',text)
  if text.strip():self.log.write(datetime.datetime.now().isoformat(timespec='seconds')+' '+text.strip()+'\n')
  self.stream.write(text)
  self.flush()
  return len(text)
 def flush(self):self.log.flush();self.stream.flush()
def host(build,bits):
 require(sys.platform=='win32' and build>=10240 and bits==64 and platform.machine().lower() in ('amd64','x86_64'),'Windows 10/11 x64 required')
def verify_manifest():
 p=Path('SHA256SUMS')
 require(w.kit.digest(p)==Path('scripts/bundle.sha256').read_text('ascii').strip(),'Manifest changed / Повреждён список файлов')
 for line in p.read_text('ascii').splitlines():
  h,n=line.split('  ',1)
  require(re.fullmatch('[a-f0-9]{64}',h) and ROOT in Path(n).resolve().parents and Path(n).is_file(),'Check file / Проверьте файл '+n)
 w.kit.verify()
import usb_drivers as usb
sys32=usb.SYS
def missing():
 result=sp.run([str(sys32/'pnputil.exe'),'/enum-drivers'],capture_output=True,timeout=60,check=True)
 return usb.missing_in(result.stdout,sys32/'DriverStore/FileRepository')
def install_driver(p):
  # Only the Windows driver utility is elevated. Windows enforces package signing.
  env=dict(os.environ,GS_INF=str(p.resolve()))
  cmd="""$ErrorActionPreference='Stop'
  $arg='/add-driver "'+$env:GS_INF+'" /install'
  $p=Start-Process -FilePath "$env:SystemRoot\\System32\\pnputil.exe" -Verb RunAs -ArgumentList $arg -PassThru -Wait -WindowStyle Hidden
  exit $p.ExitCode"""
  rc=sp.run([str(sys32/'WindowsPowerShell/v1.0/powershell.exe'),'-NoProfile','-NonInteractive','-Command',cmd],env=env).returncode
  require(rc==0,'Driver setup exit '+str(rc)+' '+p.name)
def drivers():
 todo=missing()
 if not todo:return
 print(tr('Не найдены пакеты драйверов','Missing driver packages'),todo)
 local=ROOT/'02-USB'/'mtk.cab'
 if usb.DRIVER in todo:
  print(tr('MediaTek из каталога Microsoft. Проверка SHA-256.','MediaTek from Microsoft Update. SHA-256 verified before use.'))
  print(local if local.is_file() else usb.URL)
 require(input(tr('Подготовить драйверы и установить через Windows? Введите YES > ','Prepare drivers and install through Windows? Type YES > ')).strip()=='YES','Cancelled')
 verify_manifest()
 with tempfile.TemporaryDirectory(prefix='GS700-') as tmp:
  for n in todo:
   if n==usb.DRIVER:
    try:p=usb.prepare(Path(tmp),local)
    except Exception as e:
     print(tr('Проверьте интернет или сохраните CAB по адресу выше в 02-USB/mtk.cab и повторите пункт 5.','Check your connection or save the CAB from the URL above as 02-USB/mtk.cab and retry option 5.'))
     raise
   elif n==usb.GOOGLE:p=ROOT/'02-USB'/n
   else:raise ValueError(n)
   install_driver(p)
 require(not missing(),'Check drivers / Проверьте драйверы')
def run():
 global en
 args=[x for x in sys.argv[1:] if x]
 flags={'--auto-twrp','--auto-read','--dry-run','--diagnose','--install','--drivers','--restore'}
 require(all(x in flags|{'--en','--ru'} for x in args) and len(flags.intersection(args))<=1,'Invalid command line')
 print('GS700 Linux Installer • '+VERSION+' • GSDeb 12 / 120003')
 if not args:en=input('[1] Русский   [2] English > ').strip()=='2'
 else:en='--en' in args
 host(sys.getwindowsversion().build,ctypes.sizeof(ctypes.c_void_p)*8)
 check_space(ROOT,512*1024**2)
 verify_manifest()
 print(tr('Целостность файлов проверена • SHA-256','Files verified • SHA-256'))
 print(tr('Драйверы USB','USB drivers'),missing() or 'OK')
 opt=next(iter(flags.intersection(args)),None)
 if not opt:
  print(tr('1  Установка через PreLoader или продолжение в TWRP\n2  Диагностика USB\n3  Проверка комплекта без планшета\n4  Восстановление Android из TWRP\n5  Драйверы\n6  Резервная копия без переподключения USB (только чтение)\n7  TWRP через PreLoader и установка Debian после пункта 6\n0  Выход','1  Install via PreLoader or resume in TWRP\n2  USB diagnostics\n3  Dry run without tablet\n4  Android recovery from TWRP\n5  Drivers\n6  Backup without unplugging USB (read only)\n7  Flash TWRP via PreLoader and install Debian after option 6\n0  Exit'))
  x=input('> ').strip()
  if x=='0':return
  opt={'1':'--install','2':'--diagnose','3':'--dry-run','4':'--restore','5':'--drivers','6':'--auto-read','7':'--auto-twrp'}.get(x)
  require(opt,'Invalid option')
 if opt=='--dry-run':return exercise(w)
 if opt=='--drivers':return drivers()
 if opt in ('--auto-read','--auto-twrp'):
  require(not missing(),tr('Сначала проверьте драйверы в пункте 5.','Check drivers using option 5 first.'))
  sys.argv=['wizard.py',opt]
  return w.run_once()
 if opt=='--diagnose':
  sys.argv=['wizard.py','--check-read']
  return w.run_once()
 drivers()
 if opt=='--restore':
  require(w.state()=='TWRP',tr('Сначала войдите в TWRP через меню питания.','Enter TWRP via the power menu first.'))
  print(tr('4 сохраняет TWRP и карту. 9 удаляет Linux и все файлы карты.','4 keeps TWRP and SD. 9 erases Linux and all card files.'))
  w.restore_only=True
 sys.argv=['wizard.py']
 w.run_once()
def main():
 folder=ROOT/'04-Backup'/'logs'
 folder.mkdir(exist_ok=True,parents=True)
 path=folder/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f.log')
 print('Журнал / Log',path.relative_to(ROOT))
 original=sys.stdout
 with path.open('x',encoding='utf8') as log:
  sys.stdout=Output(original,log)
  try:
   with tempfile.TemporaryDirectory(dir=ROOT,prefix='gs-work-') as d:
    tempfile.tempdir=d
    run()
   return 0
  except w.Cancelled as e:
   print(str(e),w.kit.stop_info())
   return 2
  except (Exception,SystemExit,KeyboardInterrupt) as e:
   print('STOP',w.stage,w.kit.operation,str(e) or type(e).__name__)
   print(w.kit.stop_info())
   return 1
  finally:sys.stdout=original
if __name__=='__main__':sys.exit(main())
