import sys,unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wizard
k=wizard.kit
class Backup(unittest.TestCase):
 def test_short(self):
  with patch.object(k,'tmp','/tmp/test',create=True),patch.object(k,'sh',return_value='16515072'):
   with self.assertRaises(SystemExit):k.ram_hash()
 def test_matching_copy(self):
  with tempfile.TemporaryDirectory() as d:
   old=Path.cwd()
   try:
    os.chdir(d)
    p=Path('04-Backup/Readback/test/boot1.img')
    p.parent.mkdir(parents=True)
    p.write_bytes(b'ANDROID!test')
    sha=k.digest(p)
    with patch.object(k,'folder',Path(d),create=True),patch.object(k,'work',Path(d)/'read.tmp',create=True),patch.object(k,'readpart',return_value=sha) as read,patch.object(k,'adb') as adb:
     self.assertEqual(k.backup('boot'),sha)
     self.assertEqual(read.call_count,2)
     adb.assert_not_called()
     read.return_value='0'*64
     with self.assertRaises(SystemExit):k.backup('boot')
     self.assertEqual(k.digest('boot.img'),sha)
   finally:os.chdir(old)
 def test_read_retry(self):
  with patch.object(k,'tmp','/tmp/gsdeb-abc',create=True),patch.object(k,'sh',side_effect=[k.sp.CalledProcessError(1,'adb'),'a'*64+'  /tmp/gsdeb-abc-read']) as sh,patch.object(k,'adb',return_value='3.1.0'),patch('time.sleep'):
   self.assertEqual(k.readpart('boot'),'a'*64)
   self.assertEqual(sh.call_count,2)
   for call in sh.call_args_list:self.assertNotIn('of=/dev/block',call.args[0])
 def test_write_uncertain(self):
  with patch.object(k,'power'),patch.object(k,'writing',None),patch.object(k,'tmp','/tmp/gsdeb-abc',create=True),patch.object(k,'stage_image',return_value='x'),patch.object(k,'digest',return_value='x'),patch.object(k,'ram_hash',return_value='x'),patch('builtins.input',return_value='GSDEB12'),patch.object(k,'sh',side_effect=k.sp.CalledProcessError(1,'adb')) as sh:
   with self.assertRaises(k.sp.CalledProcessError):k.flash('boot',Path('boot.img'),'GSDEB12')
   self.assertIn('не завершена',k.stop_info())
   sh.assert_called_once()
   with self.assertRaises(SystemExit):k.flash('boot',Path('boot.img'),'GSDEB12')
   sh.assert_called_once()
 def test_before_write(self):
  with patch.object(k,'writing',None),patch.object(k,'stage_image',side_effect=SystemExit('USB')),patch.object(k,'sh') as sh:
   with self.assertRaises(SystemExit):k.flash('boot',Path('boot.img'),'GSDEB12')
   sh.assert_not_called()
   self.assertIn('не начинал',k.stop_info())
