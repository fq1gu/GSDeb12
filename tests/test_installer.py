"""Host-only checks. No ADB or SP Flash Tool process is started."""
from pathlib import Path
import contextlib,io,os,struct,sys,tempfile,unittest
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard as w
card=w.win_card

class TestWizard(unittest.TestCase):
 def setUp(self):
  key_patch=patch.object(card.gs_keys,'host_id',return_value='a'*64)
  key_patch.start()
  self.addCleanup(key_patch.stop)
  self.before=Path.cwd()
  self.temp=tempfile.TemporaryDirectory()
  os.chdir(self.temp.name)
  self.addCleanup(self.temp.cleanup)
  self.addCleanup(os.chdir,self.before)
  self.addCleanup(patch.stopall)
  self.log=io.StringIO()
  patch('sys.stdout',self.log).start()
 def test_menu_twice(self):
  patch.object(w,'state',return_value='TWRP').start()
  patch.object(w,'identify').start()
  patch.object(w.kit,'verify').start()
  patch.object(w.kit,'digest',return_value=w.TW).start()
  patch.object(w.sp,'run',return_value=Mock(stdout=b'')).start()
  patch.object(w,'SCATTER',ROOT/w.SCATTER).start()
  patch('builtins.input',return_value='0').start()
  for _ in range(2):w.main()
  self.assertEqual(self.log.getvalue().count('[1/7]'),2)
 def test_refuse_active(self):
  for phase in ('CHECKING','EXTRACTING','COMPARING','FILESYSTEM'):
   shell=Mock(return_value=phase)
   with self.assertRaises(SystemExit):card.fresh_session(shell)
   self.assertEqual(shell.call_count,1)
 def test_block_unknown_mount(self):
  shell=Mock(side_effect=['READY','YES','','','1 0 179:7 / /tmp/gs12/card rw,relatime - ext4 /dev/data rw'])
  with self.assertRaises(SystemExit):card.fresh_session(shell)
  self.assertFalse(any('umount' in c.args[0] for c in shell.call_args_list))
 def test_no_resume(self):
  marker=Path('04-Backup/backup/test/boot.img')
  marker.parent.mkdir(parents=True)
  marker.write_bytes(b'protected')
  for phase in ['FAILED','READY','NONE']:
   sh=Mock(side_effect=[phase,'YES','','','1 0 179:97 / /tmp/gs12/card rw,relatime - ext4 /dev/sd rw','','','','',''])
   card.fresh_session(sh)
   calls='\n'.join(c.args[0] for c in sh.call_args_list)
   self.assertIn('umount /tmp/gs12/card',calls)
   self.assertNotIn('cat /tmp/gs12/next',calls)
   self.assertNotIn('format ',calls)
   self.assertNotIn('backup',calls)
   self.assertEqual(marker.read_bytes(),b'protected')
 def test_card_cancel_then_restart(self):
  m=bytearray(512);m[510:]=bytes([85,170]);m[450]=12
  struct.pack_into('<II',m,454,8192,61726720)
  patch.object(card.subprocess,'check_output',return_value=m).start()
  patch.object(card,'build_tools',side_effect=lambda p:p.write_bytes(b'tools')).start()
  patch.object(card,'rootfs',Path('test.gz')).start()
  card.rootfs.write_bytes(b'x'*(8*1024*1024+1))
  calls=[]
  def sh(c):
   calls.append(c)
   if c.startswith('cat /sys/class/block/'):return {'name':'TESTCARD','serial':'0x0001','type':'SD','cid':'a'*32,'dev':'179:97','start':'8192','size':'61726720' if 'p1/' in c else '61734912'}[c.split('/')[-1]]
   if c.startswith('if test -f /tmp/gs12/status'):return 'READY'
   if c.startswith('if test -d /tmp/gs12'):return 'NO'
   if c.startswith('if test -f /data/local/'):return 'NEW'
   if c=='cat /proc/mounts':return '/dev/block/mmcblk0p7 /data ext4 rw,seclabel'
   if c.startswith('sha256sum '):return 'OK'
   return ''
  def run():card.prepare(Mock(),sh,lambda p:'OK','test')
  with patch('builtins.input',side_effect=['cancel','ERASE-SD','ERASE-SD']):
   with self.assertRaises(SystemExit):run()
   self.assertFalse(any('run.sh format' in x for x in calls))
   run();run()
  self.assertEqual(sum('seek=0 ' in x for x in calls),2)
  self.assertEqual(sum('run.sh format' in x for x in calls),2)
 def test_bad_twrp(self):
  patch.object(w,'identify').start()
  patch.object(w.kit,'serial','test').start()
  patch.object(w.kit,'readpart',return_value='wrong').start()
  prepare=patch.object(card,'prepare').start()
  with self.assertRaises(SystemExit):w.twrp()
  prepare.assert_not_called()
 def test_spft_only_recovery(self):
  xml=w.ET.fromstring(w.xml('download',Path.cwd()))
  self.assertEqual([x.tag for x in xml.find('commands')],['download-only'])
  self.assertEqual([e.get('partition') for e in xml.findall('.//rom') if e.get('enable')=='true'],['RECOVERY'])
  read=w.ET.fromstring(w.xml('read',Path.cwd()))
  self.assertEqual(len(read.findall('.//readback-rom-item')),12)
  self.assertEqual([x.tag for x in read.find('commands')],['readback'])
if __name__=='__main__':unittest.main()
