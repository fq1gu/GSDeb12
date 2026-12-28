import sys,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wizard as w
class ReadTests(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory()
  self.addCleanup(d.cleanup)
  self.p=Path(d.name)
  self.addCleanup(patch.stopall)
  patch.object(w,'state',return_value=None).start()
  patch.object(w.time,'sleep').start()
  patch('builtins.print').start()
  patch.object(w,'preloader_present',return_value=False).start()
 def partial(self):
  for name,n in [('boot1',16),('recovery1',16),('nvram1',5),('boot2',16),('recovery2',7)]:
   with (self.p/(name+'.img')).open('wb') as f:f.truncate(n*1048576)
 def test_60_of_120(self):
  self.partial()
  done,text=w.read_progress(self.p)
  self.assertEqual(done,60*1048576)
  self.assertIn('pro_info1 0.0/3',text)
  self.assertIn('60.0/120 МиБ 50%',text)
 def test_timeout_retry(self):
  first=Mock()
  first.poll.return_value=None
  first.wait.side_effect=[subprocess.TimeoutExpired('read',0.5),1]
  second=Mock(returncode=0)
  second.poll.return_value=0
  def launch(*args,**kwargs):
   if not (self.p/'failed-1').exists():
    self.partial()
    return first
   self.assertFalse((self.p/'recovery2.img').exists())
   kwargs['stdout'].write(b'Readback Succeeded.\nAll command exec done!')
   return second
  with patch.object(w.sp,'Popen',side_effect=launch) as popen,patch.object(w.time,'monotonic',side_effect=[0,5,50,51,52]),patch.object(w,'verify_copies') as verify:
   w.spft('read',self.p)
   self.assertEqual(popen.call_count,2)
   first.terminate.assert_called_once()
   second.terminate.assert_not_called()
   verify.assert_called_once()
   self.assertEqual((self.p/'failed-1/recovery2.img').stat().st_size,7*1048576)
 def test_three_attempts(self):
  with patch.object(w,'read_attempt',return_value=False) as read:
   with self.assertRaises(SystemExit):w.spft('read',self.p)
   self.assertEqual(read.call_count,3)
 def test_write_never_retried(self):
  proc=Mock(returncode=1)
  proc.poll.return_value=1
  with patch.object(w.kit,'digest',return_value=w.TW),patch.object(w.sp,'Popen',return_value=proc) as start,patch('builtins.input',return_value=''):
   with self.assertRaises(SystemExit):w.spft('download',self.p)
   start.assert_called_once()
   proc.terminate.assert_not_called()
 def test_bad_copy(self):
  self.partial()
  with self.assertRaises(SystemExit):w.verify_copies(self.p)

 def test_old_port_blocks_retry(self):
  with patch.object(w,'preloader_present',side_effect=[True,True,False]),patch.object(w.time,'sleep') as sleep:
   w.wait_disconnect()
   self.assertEqual(sleep.call_count,2)
 def test_occupied_port_stops(self):
  with patch.object(w,'preloader_present',return_value=True),patch.object(w.time,'monotonic',side_effect=[0,301]):
   with self.assertRaises(SystemExit):w.wait_disconnect()
 def test_logged_completion_only(self):
  self.partial()
  (self.p/'read.log').write_text('Readback inited...\nfile_path(X:\\boot1.img)\n100% of data readback to PC,(16777216 / 16777216)\nReadback inited...\nfile_path(X:\\recovery2.img)\n100% of data readback to PC,(16777216 / 16777216)')
  self.assertEqual(w.complete_files(self.p),{'boot1.img'})
 def test_remaining_xml(self):
  for n,_ in w.read_files()[:6]:(self.p/n).touch()
  x=w.ET.fromstring(w.xml('read',self.p))
  items=x.findall('.//readback-rom-item')
  self.assertEqual([Path(i.text).name for i in items],[n for n,_ in w.read_files()[6:]])
  self.assertEqual([i.get('readback-index') for i in items],list(map(str,range(6))))
