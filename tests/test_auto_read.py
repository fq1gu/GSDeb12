import os,sys,unittest,tempfile,contextlib
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wizard as w
class AutoRead(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
  self.log=self.root/'read.log'
  self.log.write_text('Readback ::Create\nScanning USB port...')
  self.proc=Mock()
  self.proc.poll.return_value=None
  self.adb=patch.object(w.sp,'run',return_value=Mock(returncode=0)).start()
  patch.object(w.kit,'serial','MOCKGS700').start()
  self.check=patch.object(w,'check_auto_device',return_value='tag').start()
 def test_full_request(self):
  data=w.xml('read',self.root)
  w.check_auto_job(data,self.root)
  for bad in [w.xml('download',self.root),data.replace(b'enable="false"',b'enable="true"'),data.replace(b'0x2d80000',b'0x0'),data.replace(b'boot1.img',b'boot2.img')]:
   with self.assertRaises(SystemExit):w.check_auto_job(bad,self.root)
 def test_wait_then_single_reboot(self):
  self.log.write_text('Readback ::Create')
  def scanning(_):
   self.adb.assert_not_called()
   self.log.write_text('Readback ::Create\nScanning USB port...')
  with patch.object(w.time,'sleep',side_effect=scanning):
   w.reboot_for_read(self.proc,self.log,'tag')
  self.check.assert_called_once_with('tag')
  self.adb.assert_called_once()
  self.assertEqual(self.adb.call_args.args[0],[w.kit.ADB,'-s','MOCKGS700','reboot'])
 def test_early_exit(self):
  self.proc.poll.return_value=1
  with self.assertRaises(SystemExit):w.reboot_for_read(self.proc,self.log,'tag')
  self.adb.assert_not_called()
 def test_unexpected_device(self):
  self.check.side_effect=SystemExit('wrong')
  with self.assertRaises(SystemExit):w.reboot_for_read(self.proc,self.log,'tag')
  self.adb.assert_not_called()
 def test_no_scan(self):
  self.log.write_text('Readback ::Create')
  with patch.object(w.time,'monotonic',side_effect=[0,20]),self.assertRaises(SystemExit):w.reboot_for_read(self.proc,self.log,'tag')
  self.adb.assert_not_called()
 def test_already_connected(self):
  self.log.write_text('Readback ::Create\nScanning USB port...\nUSB port is obtained.')
  with self.assertRaises(SystemExit):w.reboot_for_read(self.proc,self.log,'tag')
  self.adb.assert_not_called()
 def test_cancel_no_spft(self):
  with patch('builtins.input',return_value='0'),patch.object(w.sp,'Popen') as p,self.assertRaises(w.Cancelled):w.auto_backup()
  p.assert_not_called()
 def test_never_fall_into_install(self):
  with patch.object(w,'checkfiles'),patch.object(w,'auto_backup') as a,patch.object(w,'transition') as t,patch.object(sys,'argv',['wizard.py','--auto-read']):
   w.main()
   t.assert_not_called()
   a.assert_called_once()
 def test_failed_attempt_not_bound(self):
  with contextlib.chdir(self.root),patch.object(w,'read_attempt',return_value=False) as read,patch('builtins.input',return_value='READ'),self.assertRaises(SystemExit):
   w.auto_backup()
  read.assert_called_once()
  self.assertFalse(list(self.root.rglob('device.sha256')))
 def report(self):
  parts=['USB port detected: usb#vid_0e8d&pid_2000','executing Readback command...']
  for i,(name,offset,size) in enumerate(w.PARTS*2):
   filename=name+str(1+i//len(w.PARTS))+'.img'
   parts+=['Readback inited...',f'storage(2), addr({offset:#x}), length({size:#x}), file_path({self.root/filename})']
   if name in ('boot','recovery','nvram'):
    parts.append(f'100% of data readback to PC,({size} / {size})')
  return '\n'.join(parts+['Readback Succeeded.','All command exec done!'])
 def test_report_without_extra_percentages(self):
  w.validate_auto_report(self.report())
 def test_report_missing_or_changed(self):
  text=self.report()
  for token in ['Readback Succeeded.','All command exec done!','0x900000','0x300000','pro_info2.img','protect_s2.img','Readback inited...','100%','vid_0e8d','executing Readback command']:
   with self.subTest(token=token), self.assertRaises(SystemExit):w.validate_auto_report(text.replace(token,'wrong',1))
  with self.assertRaises(SystemExit):w.validate_auto_report(text+'\nReadback Fail')
 def test_no_success_with_missing_files(self):
  self.log.write_text(self.report())
  with self.assertRaises(SystemExit):w.verify_auto_files(self.root)
