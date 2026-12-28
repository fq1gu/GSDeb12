from pathlib import Path
import tempfile,sys,os,struct,hashlib,unittest,subprocess
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wizard as w
card=w.win_card
class Staging(unittest.TestCase):
 def setUp(self):
  key_patch=patch.object(card.gs_keys,'host_id',return_value='a'*64)
  key_patch.start()
  self.addCleanup(key_patch.stop)
  before=Path.cwd()
  d=tempfile.TemporaryDirectory()
  self.addCleanup(d.cleanup)
  self.addCleanup(os.chdir,before)
  os.chdir(d.name)
  self.addCleanup(patch.stopall)
  self.cid='b'*32
  m=bytearray(512);m[510:]=bytes([85,170]);m[450]=12
  struct.pack_into('<II',m,454,8192,61726720)
  patch.object(card.subprocess,'check_output',return_value=m).start()
  patch.object(card,'rootfs',Path('mock.gz')).start()
  body=b'a'*2097152
  card.rootfs.write_bytes(body+b'end')
  self.prefix=hashlib.sha256(body).hexdigest()
  self.cmd=[]
  self.sent=False
  self.adb=Mock()
 def sh(self,c):
  self.cmd.append(c)
  if c.startswith('cat /sys/class/block/'):return {'name':'TESTCARD','serial':'0x0001','type':'SD','cid':self.cid,'dev':'179:97','start':'8192','size':'61726720' if 'p1/' in c else '61734912'}[c.split('/')[-1]]
  if c.startswith('if test -f /tmp/gs12/active'):return self.cid
  if c.startswith('if test -f /tmp/gs12/status'):return 'READY' if self.sent else 'NONE'
  if c.startswith('stat -t'):return '/tmp/gs12/card/source.gz 2097153 4096 81b6'
  if c.startswith('dd if='):return self.prefix
  if c.startswith('sha256sum '):return 'OK'
  if c.startswith('getprop'):return '3.1.0'
  if 'run.sh unpack' in c:self.sent=True
  return ''
 def resume(self):
  card.prepare(self.adb,self.sh,lambda p:'OK','test',True)
 def test_bad_prefix(self):
  self.prefix='bad'
  with self.assertRaises(SystemExit):self.resume()
  self.adb.assert_not_called()
 def test_restart_after_disconnect(self):
  self.adb.side_effect=[subprocess.CalledProcessError(1,'adb'),None]
  with patch.object(card.time,'sleep'):self.resume()
  self.assertEqual(self.adb.call_count,2)
  self.assertTrue(any('seek=32 ' in c for c in self.cmd))
  self.assertFalse(any('format ' in c for c in self.cmd))
 def test_no_stock(self):
  with self.assertRaises(SystemExit):w.stock_pair()
 def test_no_unknown_boot(self):
  with patch.object(w,'stock_pair'),patch.object(w.kit,'digest',return_value='new'),patch.object(w.kit,'flash') as flash:
   with self.assertRaises(SystemExit):w.full_restore('unknown')
   flash.assert_not_called()

 def prepared(self,active=None,archive='OK',status='READY'):
  def shell(cmd):
   if cmd.startswith('if test -f /tmp/gs12/status'):return status
   if cmd.startswith('if test -f /tmp/gs12/active'):return active or self.cid
   if cmd.startswith('if test -f /tmp/gs12/archive.sha256'):return archive
   return self.sh(cmd)
  with patch.object(w.kit,'sh',side_effect=shell),patch.object(w.kit,'adb',self.adb),patch.object(w.kit,'digest',return_value='OK'),patch('builtins.input',side_effect=AssertionError('unexpected erase')),patch.object(card,'fresh_session',side_effect=AssertionError('session reset')):
   return w.prepare_install_card(False)
 def test_prepared_card_menu_one(self):
  self.assertEqual(self.prepared(),self.cid)
  self.adb.assert_not_called()
 def test_prepared_card_wrong_archive(self):
  with self.assertRaises(SystemExit):self.prepared(archive='other')
  self.adb.assert_not_called()
 def test_prepared_card_swapped(self):
  with self.assertRaises(SystemExit):self.prepared(active='c'*32)
  self.adb.assert_not_called()
 def test_new_card_still_requires_format_flow(self):
  with patch.object(w.kit,'sh',return_value='NONE'),patch.object(card,'prepare') as prepare:
   w.prepare_install_card(False)
   self.assertFalse(prepare.call_args.kwargs['resume'])
 def test_explicit_resume_stays_resume(self):
  with patch.object(w.kit,'sh',side_effect=AssertionError),patch.object(card,'prepare') as prepare:
   w.prepare_install_card(True)
   self.assertTrue(prepare.call_args.kwargs['resume'])
