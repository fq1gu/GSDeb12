"""Exercise both USB endpoints without attaching or modifying a device."""
import importlib.util,io,os,queue,sys,threading,types,subprocess,tempfile,unittest,struct
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'USB')]
import wizard as w,gs_keys as keys,gs700_usb as client,gs_terminal as terminal
spec=importlib.util.spec_from_file_location('gs_device', ROOT/'USB/gs-usb.py')
svc=importlib.util.module_from_spec(spec)
spec.loader.exec_module(svc)

class Pairing(unittest.TestCase):
 def setUp(self):
  temp=tempfile.TemporaryDirectory()
  self.addCleanup(temp.cleanup)
  env=patch.dict(os.environ,LOCALAPPDATA=temp.name)
  env.start()
  self.addCleanup(env.stop)
 def test_profile(self):
  with self.assertRaises(RuntimeError):keys.load()
  self.assertFalse(keys.seed_path().exists())
  public=keys.host_id(True)
  self.assertEqual(keys.host_id(),public)
  self.assertEqual(keys.host_id(True),public)
  self.assertNotIn(keys.load(),keys.seed_path().read_bytes())
  keys.seed_path().write_bytes(b'broken')
  with self.assertRaises(OSError):keys.host_id(True)
  self.assertEqual(keys.seed_path().read_bytes(),b'broken')
 def test_card_before_boot(self):
  pub=keys.host_id(True)
  def read(value):
   def sh(cmd):
    if cmd.startswith('cat /sys/class/block/'):
     return {'cid':'d'*32,'type':'SD','dev':'179:97'}[cmd.split('/')[-1]]
    if 'cat root/etc/gsdeb/usb-host.hex' in cmd:return value
    return ''
   with patch.object(w.kit,'sh',side_effect=sh) as call:
    try:return w.kit.check_card()
    finally:self.assertTrue(any(c.args[0]=='umount /tmp/gsdeb-card' for c in call.call_args_list))
  self.assertEqual(read(pub),'d'*32)
  for other in ('',keys.public(os.urandom(32)).hex()):
   with self.assertRaises(SystemExit):read(other)
 def test_card_shell(self):
  code=(ROOT/'05-microSD/card-twrp.sh').read_text('utf8')
  bash=Path(os.environ['ProgramFiles'])/'Git/bin/bash.exe'
  with tempfile.TemporaryDirectory() as out:
   base=Path(out)
   (base/'card/root/etc/gsdeb').mkdir(parents=True)
   folder=base/'card/root/usr/local/bin'
   folder.mkdir(parents=True)
   for n in ('gs-usb.py','gs_keys.py'):(folder/n).write_bytes((ROOT/'USB'/n).read_bytes())
   start=code.index(' test "$'+'{#6}')
   stage=code[start:code.index(' echo CHECKING >status')]+code[code.index(' test -s card/root/usr/local/bin/gs-usb.py'):code.index(' rm card/source.gz')]
   p=base/'card.sh'
   p.write_bytes(('set -eu\nchown() { :; }\n'+stage).encode())
   def run(key):
    return subprocess.run([str(bash),'card.sh','unpack','id','size','start','sha',key],cwd=base,timeout=15,capture_output=True).returncode
   for bad in ('x'*64,'0'*63):self.assertNotEqual(run(bad),0)
   actual=keys.host_id(True)
   self.assertEqual(run(actual),0)
   self.assertNotEqual(run('b'*64),0)
   self.assertEqual((base/'card/root/etc/gsdeb/usb-host.hex').read_text().strip(),actual)
 def test_install_args(self):
  self.assertIn('unpack {args} {digest(rootfs)} {public}',(ROOT/'05-microSD/win_card.py').read_text('utf8'))
  self.assertEqual(keys.host_id(True),keys.host_id())
 def test_bundled_files(self):
  for n in ('gs-direct-start','gs-usb.py','gs_keys.py'):
   b=(ROOT/'USB'/n).read_bytes()
   self.assertNotIn(b'\r',b)
   if n.endswith('.py'):compile(b,n,'exec')
  script=(ROOT/'USB/gs-direct-start').read_text()
  self.assertIn('/usr/bin/python3 -I -u /usr/local/bin/gs-usb.py',script)
  self.assertIn('if [ -s /etc/gsdeb/usb-host.hex ]',script)
  self.assertIn('exec /bin/su',script)

class Loopback(client.USB):
 def __init__(self):
  self.size=512
  self.rx=130
  self.tohost=queue.Queue()
  self.todevice=queue.Queue()
 def io(self,p):
  if isinstance(p,int):return self.tohost.get(timeout=5)
  if p:self.todevice.put(p)
 def timeout(self,*a):pass

class Channel(unittest.TestCase):
 def setUp(self):
  self.seed=os.urandom(32)
  self.usb=Loopback()
  self.errors=[]
  def read(fd,count):
   if fd==10:return self.usb.todevice.get(timeout=4)
   return os.read(fd,count)
  def write(fd,b):
   self.usb.tohost.put(b)
   return len(b)
  def shell(args,**kw):
   self.assertEqual(args,[b'/bin/sh',b'-c',b'echo GS700'])
   return subprocess.Popen([sys.executable,'-c','print("GS700")'],stdout=subprocess.PIPE,stdin=subprocess.DEVNULL)
  self.process=Mock(side_effect=shell)
  self.patchers=[patch.object(svc,'os',types.SimpleNamespace(read=read,write=write,urandom=os.urandom)),patch.object(svc,'subprocess',types.SimpleNamespace(Popen=self.process,STDOUT=subprocess.STDOUT,PIPE=subprocess.PIPE,DEVNULL=subprocess.DEVNULL,TimeoutExpired=subprocess.TimeoutExpired))]
  for p in self.patchers:p.start();self.addCleanup(p.stop)
  def device():
   try:svc.session(10,11,keys.public(self.seed))
   except Exception as e:self.errors.append(e)
  self.thread=threading.Thread(target=device,daemon=True)
  self.thread.start()
 def tearDown(self):
  self.thread.join(6)
  self.assertFalse(self.thread.is_alive())
  self.assertEqual(self.errors,[])
 def test_authorized_command(self):
  self.usb.connect(client.request(['echo','GS700']),self.seed)
  buf=io.BytesIO()
  with patch.object(sys,'stdout',types.SimpleNamespace(buffer=buf)):self.usb.command()
  self.assertEqual(buf.getvalue().strip(),b'GS700')
  self.process.assert_called_once()
 def test_other_pc_rejected(self):
  with self.assertRaises(RuntimeError):self.usb.connect(client.request(['echo','GS700']),os.urandom(32))
  self.process.assert_not_called()
 def test_normal_adb_does_not_open_shell(self):
  self.usb.send('CNXN',0x1000000,4096,b'host::\0')
  self.assertEqual(self.usb.recv()[0],b'CLSE')
  self.process.assert_not_called()
 def test_terminal_request(self):
  cmd=client.request([])
  self.assertLessEqual(len(cmd),4000)
  self.assertIn(b'pty.fork()',cmd)
  self.assertIn(b'gs-welcome',cmd)
  self.usb.connect(b'shell:\0',self.seed)
  self.assertEqual(self.usb.recv()[0],b'OKAY')
  self.assertEqual(self.usb.recv()[0],b'CLSE')
 def test_console_frame(self):
  self.usb.connect(b'shell:\0',self.seed)
  con=Mock()
  con.input.return_value=b'id\n'
  con.size.return_value=(24,80)
  frames=[]
  def exchange(b):
   if isinstance(b,bytes):frames.append(b)
   else:return (b'\xff\xff' if len(frames)==2 else b'\x02\x00ok').ljust(b,b'\0')
  terminal.session(dict(recv=self.usb.recv,io=exchange),con)
  self.assertEqual(frames[0][:13],struct.pack('<4sHHH',b'GST1',24,80,3)+b'id\n')
  con.output.assert_called_once_with(b'ok')

class AdbRelease(unittest.TestCase):
 def test_leave_other_devices_alone(self):
  with patch.object(w.time,'sleep'),patch.object(w.sp,'check_output',return_value=b'List of devices attached\nOTHER\tdevice\n'),patch.object(w.sp,'run') as command:
   w.release_install_adb()
   command.assert_not_called()
 def test_empty_adb(self):
  with patch.object(w.time,'sleep'),patch.object(w.sp,'check_output',return_value=b'List of devices attached\r\n\r\n'),patch.object(w.sp,'run') as command:
   w.release_install_adb()
   self.assertEqual(command.call_args.args[0],[w.kit.ADB,'kill-server'])
 def test_failed_release_does_not_repeat_boot(self):
  with patch.object(w.time,'sleep'),patch.object(w.sp,'check_output',side_effect=OSError()),patch.object(w.sp,'run') as command,patch.object(w.kit,'flash') as flash:
   w.release_install_adb()
   command.assert_not_called()
   flash.assert_not_called()
