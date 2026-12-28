import sys,unittest,os,struct,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
import wizard as w
import runner,dry
c=w.win_card
class Safety(unittest.TestCase):
 def test_windows(self):
  with patch.object(runner.platform,'machine',return_value='AMD64'):
   for i in [19045,22631]:runner.host(i,64)
   for i,b in [(7601,64),(22631,32)]:
    with self.assertRaises(RuntimeError):runner.host(i,b)
 def test_mbr(self):
  self.assertEqual(c.geometry(c.new_mbr(61734912)),(8192,61726720))
  for off in [450,462,510]:
   m=bytearray(c.new_mbr(61734912));m[off]=0xee
   with self.assertRaises(SystemExit):c.geometry(m)
  for size in (2048,2**32):
   with self.assertRaises(SystemExit):c.new_mbr(size)
 def test_drive_path(self):
  for target in ['C:/Windows','../sd.img',r'\\.\PhysicalDrive0','/dev/sda']:
   with self.assertRaises(RuntimeError):dry.safe_file(Path.cwd(),target)
 @patch.object(c.gs_keys,'host_id',return_value='b'*64)
 def test_card_removed(self,host_id):
  for wrong in ['MMC','179:7','']:
   sh=Mock(side_effect=['f'*32,wrong])
   with self.assertRaises(SystemExit):c.prepare(Mock(),sh,Mock(),'test')
   self.assertEqual(sh.call_count,2)
 def test_card_replaced(self):
  def sh(cmd):
   if cmd.startswith('cat ') and cmd.endswith('/size'):return '61734912'
   if cmd.startswith('sha256sum '):return c.hashlib.sha256(c.new_mbr(61734912)).hexdigest()
   self.assertNotIn('of=/dev/',cmd)
   return 'x'
  with patch('builtins.input',return_value='PARTITION-SD'):
   with self.assertRaisesRegex(SystemExit,'MBR changed'):c.initialize_blank(Mock(),sh,'a'*32,'test',lambda i:bytes(512) if i else b'changed')
 def test_power(self):
  for level in ('','unknown','49','110'):
   with patch.object(w.kit,'adb',return_value=level),self.assertRaises(SystemExit):w.kit.power()
 def test_small_disk(self):
  with patch.object(dry.shutil,'disk_usage',return_value=Mock(free=1)),self.assertRaises(RuntimeError):dry.check_space(Path.cwd(),512)
 def test_no_driver_consent(self):
  with patch.object(runner,'missing',return_value=['MTK-Preloader/usbvcom.inf']),patch('builtins.input',return_value='NO'),patch.object(runner.sp,'run') as r:
   with self.assertRaises(RuntimeError):runner.drivers()
   r.assert_not_called()
 def test_missing_scatter(self):
  s=(ROOT/w.SCATTER).read_text()
  w.validate_scatter(s)
  for broken in (s.replace('0x2d80000','0x1'),s.replace('is_download: false','is_download: true'),s.replace('MT8127','MT9999')):
   with self.assertRaises(SystemExit):w.validate_scatter(broken)
 def test_missing_archive(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'archive.gz'
   with self.assertRaises(FileNotFoundError):dry.audit(f)
   f.write_bytes(b'wrong')
   with self.assertRaises((OSError,ValueError)):dry.audit(f)
 def test_no_automatic_flash(self):
  with patch.object(w,'state',return_value=None),patch.object(w,'identify') as m:
   self.assertIsNone(w.transition())
   m.assert_not_called()
 def test_cancelled_blank(self):
  a=Mock()
  with patch('builtins.input',return_value='no'),self.assertRaises(SystemExit):c.initialize_blank(a,lambda cmd:'61734912','f'*32,'test',lambda i:bytes(512))
  a.assert_not_called()
