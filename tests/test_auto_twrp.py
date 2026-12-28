import sys,unittest,contextlib,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard as w
class AutoTwrp(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
  self.enterContext(contextlib.chdir(self.root))
  self.cmd=patch.object(w.sp,'run',return_value=Mock(returncode=0)).start()
  self.create=patch.object(w.sp,'Popen').start()
  patch.object(w.kit,'serial','MOCKGS700').start()
  patch.object(w,'check_auto_device',return_value='tag').start()
  self.power=patch.object(w.kit,'power').start()
  self.backup=patch.object(w,'bound_backup',return_value='backup').start()
  patch.object(w,'SCATTER',ROOT/w.SCATTER).start()
  patch.object(w.kit,'verify').start()
  patch.object(w.kit,'digest',return_value=w.TW).start()
  patch.object(w.sp,'check_output',return_value=b'').start()
 def test_job(self):
  data=w.xml('download',self.root)
  w.check_recovery_job(data)
  for s in [b'RECOVERY',b'download-only',b'enable="true"',b'index="10"',b'recovery.img']:
   with self.assertRaises((SystemExit,w.ET.ParseError)):w.check_recovery_job(data.replace(s,b'other'))
  with self.assertRaises(SystemExit):w.check_recovery_job(w.xml('read',self.root))
 def test_no_backup(self):
  self.backup.side_effect=SystemExit('no backup')
  with self.assertRaises(SystemExit):w.auto_twrp()
  self.create.assert_not_called()
 def test_recheck_before_reboot(self):
  f=self.root/'download.log'
  f.write_text('Download Command::Create\nScanning USB port...')
  p=Mock()
  p.poll.return_value=None
  self.power.side_effect=SystemExit('low')
  with self.assertRaises(SystemExit):w.await_flash_scan(p,f,'tag')
  self.cmd.assert_not_called()
 def test_cancel(self):
  with patch('builtins.input',return_value='0'),self.assertRaises(w.Cancelled):w.auto_twrp()
  self.create.assert_not_called()
 def test_changed_backup(self):
  self.backup.side_effect=['old','new']
  with patch('builtins.input',return_value='TWRP'),self.assertRaises(SystemExit):w.auto_twrp()
  self.create.assert_not_called()
 def test_no_repeat_on_error(self):
  p=Mock(returncode=1)
  p.poll.side_effect=[None,None,1]
  def launch(*args,**kw):
   kw['stdout'].write(b'Download Command::Create\nScanning USB port...\n')
   kw['stdout'].flush()
   return p
  self.create.side_effect=launch
  with patch('builtins.input',return_value='TWRP'),patch.object(w,'wait_recovery') as wait,self.assertRaises(SystemExit):w.auto_twrp()
  self.create.assert_called_once()
  self.cmd.assert_called_once()
  self.assertEqual(self.cmd.call_args.args[0][-2:],['MOCKGS700','reboot'])
  p.terminate.assert_not_called()
  wait.assert_not_called()
 def test_scan(self):
  self.assertFalse(w.flash_scan('Download Command::Create'))
  for text in ['USB port is obtained','BROM connected','Readback ::Create','Download Fail']:
   with self.assertRaises(SystemExit):w.flash_scan('Download Command::Create\nScanning USB port...\n'+text)
 def test_option(self):
  with patch.object(w,'checkfiles'),patch.object(sys,'argv',['wizard.py','--auto-twrp']),patch.object(w,'auto_twrp') as auto:
   w.main()
   auto.assert_called_once()
 def test_factory_then_android(self):
  with patch.object(w,'transition',side_effect=['Factory Mode','Factory Mode',None,'Android starting','Android','Android','TWRP']),patch.object(w.time,'sleep'),patch.object(w,'identify') as ident,patch.object(w,'device_tag',return_value='tag') as device,patch('builtins.input',side_effect=AssertionError):
   self.assertTrue(w.wait_recovery(True,'MOCKGS700',after_flash='tag'))
   self.assertEqual(ident.call_count,2)
   device.assert_called_once()
   self.cmd.assert_called_once()
   self.assertEqual(self.cmd.call_args.args[0][-3:],['MOCKGS700','reboot','recovery'])
   self.create.assert_not_called()
 def test_factory_stays(self):
  with patch.object(w,'transition',return_value='Factory Mode'),patch.object(w.time,'sleep'),self.assertRaises(SystemExit):
   w.wait_recovery(True,'MOCKGS700',after_flash='tag')
  self.cmd.assert_not_called()
 def test_changed_device_after_factory(self):
  with patch.object(w,'transition',side_effect=['Factory Mode','Android','Android']),patch.object(w.time,'sleep'),patch.object(w,'identify'),patch.object(w,'device_tag',return_value='new'),self.assertRaises(SystemExit):
   w.wait_recovery(True,'MOCKGS700',after_flash='tag')
  self.cmd.assert_not_called()
 def test_factory_after_reboot_no_loop(self):
  with patch.object(w,'transition',side_effect=['Android','Android','Factory Mode']),patch.object(w.time,'sleep'),patch.object(w,'identify'),patch.object(w,'device_tag',return_value='tag'):
   self.assertFalse(w.wait_recovery(True,'MOCKGS700',after_flash='tag'))
  self.cmd.assert_called_once()
