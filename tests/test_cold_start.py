import sys,unittest,contextlib
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard as w

class ColdStart(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  patch.object(w.kit,'serial','GS').start()
  patch.object(w.kit,'tmp','/tmp/test',create=True).start()
  self.adb=patch.object(w.kit,'adb',side_effect=AssertionError('unexpected adb')).start()
  self.sh=patch.object(w.kit,'sh').start()
  self.device=patch.object(w,'device_tag',return_value='tag').start()
  self.stage=patch.object(w,'state',return_value='TWRP').start()
  self.transition=patch.object(w,'transition',return_value='Android').start()
  self.ident=patch.object(w,'identify').start()
  patch.object(w.time,'sleep').start()
 def test_full_disconnect_and_mount(self):
  self.transition.side_effect=['TWRP',None,'Factory Mode',None,'Android starting','Android']
  self.sh.side_effect=['','','CONFIGURED','1','','','cid','/dev/block/vold/179:97 /mnt/media_rw/sdcard1 vfat rw 0 0']
  w.finish_restore('GS','tag','cid')
  command=self.sh.call_args_list[5].args[0]
  self.assertIn('nohup setsid sh',command)
  self.assertNotIn('reboot',command)
  self.assertIn('DISCONNECTED',command)
  self.assertIn('setprop sys.powerctl shutdown',command)
  self.assertEqual(self.transition.call_count,6)
  self.adb.assert_not_called()
 def test_boot_only_no_worker_if_unknown_usb(self):
  self.sh.side_effect=['','','UNKNOWN']
  w.finish_restore('GS','tag')
  self.assertEqual(self.sh.call_count,3)
  self.adb.assert_not_called()
 def test_no_shutdown_if_not_connected(self):
  self.sh.side_effect=['CONFIGURED','0']
  self.assertFalse(w.arm_shutdown())
  self.assertEqual(self.sh.call_count,2)
 def test_unsupported(self):
  self.sh.side_effect=['CONFIGURED','1',SystemExit('no setprop')]
  self.assertFalse(w.arm_shutdown())
  self.assertEqual(self.sh.call_count,3)
 def test_no_shutdown_if_tablet_changed(self):
  with self.assertRaises(SystemExit):w.finish_restore('GS','other')
  self.sh.assert_not_called()
 def test_no_success_factory(self):
  self.transition.return_value='Factory Mode'
  with self.assertRaises(SystemExit):w.verify_android('GS','tag')
  self.adb.assert_not_called()
  self.ident.assert_not_called()
 def test_wrong_tablet_after_power(self):
  with self.assertRaises(SystemExit):w.verify_android('OTHER','tag')
  with self.assertRaises(SystemExit):w.verify_android('GS','other')
 def test_wrong_card(self):
  self.sh.return_value='other'
  with self.assertRaises(SystemExit):w.verify_android('GS','tag','cid')
 def test_wait_for_mount(self):
  self.sh.side_effect=['cid','/dev/fuse /storage/sdcard1 fuse rw','cid','/dev/block/mmcblk1p1 /mnt/media_rw/sdcard1 vfat rw']
  w.verify_android('GS','tag','cid')
  self.assertEqual(self.transition.call_count,2)
 def test_stop_if_no_fat(self):
  self.sh.side_effect=lambda cmd:'cid' if cmd.endswith('/cid') else '/dev/block/mmcblk1p1 /external_sd ext4 rw'
  with self.assertRaises(SystemExit):w.verify_android('GS','tag','cid')
 def test_linux_reboot_unchanged(self):
  self.adb.side_effect=None
  w.boot_done()
  self.adb.assert_called_once_with('reboot')
