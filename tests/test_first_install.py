"""Exercise the actual Android menu with two simulated SPFT processes."""
import sys,unittest,contextlib,tempfile,io
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard as w
import test_auto_read as fixtures

class FirstInstall(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
  self.enterContext(contextlib.chdir(self.root))
  self.out=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
  self.actions=[]
  self.result='ok'
  self.inputs=patch('builtins.input',side_effect=['1','TWRP']).start()
  patch.object(sys,'argv',['wizard.py']).start()
  patch.object(w.kit,'serial','MOCKGS700').start()
  patch.object(w,'stage',w.stage).start()
  patch.object(w.time,'sleep').start()
  patch.object(w,'SCATTER',ROOT/w.SCATTER).start()
  patch.object(w,'checkfiles').start()
  patch.object(w,'identify').start()
  patch.object(w.kit,'verify').start()
  patch.object(w.kit,'digest',return_value=w.TW).start()
  patch.object(w.sp,'check_output',return_value=b'').start()
  patch.object(w,'stop_android',side_effect=AssertionError('legacy shutdown')).start()
  patch.object(w,'recovery_written',side_effect=AssertionError('legacy unplug')).start()
  patch.object(w,'check_auto_device',return_value='tag').start()
  self.copies=patch.object(w,'verify_copies').start()
  self.tag=patch.object(w,'device_tag',return_value='tag').start()
  self.power=patch.object(w.kit,'power').start()
  self.transition=patch.object(w,'transition',side_effect=['Android',None,'Android starting','Android',None,'Android','Android','TWRP']).start()
  patch.object(w,'state',return_value='TWRP').start()
  self.twrp=patch.object(w,'twrp').start()
  self.create=patch.object(w.sp,'Popen',side_effect=self.launch).start()
  patch.object(w.sp,'run',side_effect=self.reboot).start()
 def launch(self,args,**kw):
  self.stream=kw['stdout']
  self.job=Path(args[2]).stem
  self.actions.append(self.job)
  self.proc=Mock(returncode=0)
  self.proc.poll.return_value=None
  self.stream.write((('Readback ::Create' if self.job=='read' else 'Download Command::Create')+'\nScanning USB port...\n').encode())
  self.stream.flush()
  return self.proc
 def reboot(self,args,**kw):
  self.assertEqual(args[:4],[w.kit.ADB,'-s','MOCKGS700','reboot'])
  if args[4:]==['recovery']:
   self.actions.append('recovery')
  else:
   self.assertEqual(len(args),4)
   self.actions.append('reboot')
   if self.job=='read':report=fixtures.AutoRead.report(self)
   else:report='USB port detected: usb#vid_0e8d&pid_2000\n100% of image data\nDownload Succeeded.\nAll command exec done!'
   if self.result==self.job:report='Failed'
   self.stream.write(report.encode())
   self.stream.flush()
   self.proc.poll.return_value=0
  return Mock(returncode=0)
 def test_automatic(self):
  w.main()
  self.assertEqual(self.actions,['read','reboot','download','reboot','recovery'])
  self.assertEqual(self.inputs.call_count,2)
  self.assertGreaterEqual(self.copies.call_count,3)
  self.twrp.assert_called_once()
  self.assertNotIn('ОТКЛЮЧИТЕ USB',self.out.getvalue())
 def test_failed_read(self):
  self.result='read'
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_failed_verification(self):
  self.copies.side_effect=SystemExit('bad images')
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_wait_factory(self):
  self.transition.side_effect=['Android']+['Factory Mode']*150
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_device_changed(self):
  self.tag.side_effect=['tag','wrong']
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_changed_folder(self):
  with patch.object(w,'bound_backup',return_value=Path('old')),self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_low_battery_before_write(self):
  self.power.side_effect=[None,None,SystemExit('low')]
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_timeout(self):
  self.transition.side_effect=['Android']+[None]*150
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot'])
 def test_failed_write(self):
  self.result='download'
  with self.assertRaises(SystemExit):w.main()
  self.assertEqual(self.actions,['read','reboot','download','reboot'])
  self.twrp.assert_not_called()
 def test_immediate_twrp(self):
  self.transition.side_effect=['Android','Android',None,'TWRP']
  w.main()
  self.assertEqual(self.actions,['read','reboot','download','reboot'])
  self.twrp.assert_called_once()
