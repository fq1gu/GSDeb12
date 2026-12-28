import sys,unittest,re
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wizard
k=wizard.kit
class Protocol(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  patch.object(k,'su',False,create=True).start()
  patch.object(k,'tmp','/tmp/gsdeb-abc',create=True).start()
  patch.object(k.secrets,'token_hex',return_value='abc').start()
 def test_eof_retry(self):
  with patch.object(k,'adb',side_effect=['','3.1.0','a'*64+'  /tmp/gsdeb-abc-read\nGSRC_abc=0']) as a,patch('time.sleep'):
   self.assertEqual(k.readpart('recovery'),'a'*64)
   self.assertEqual(a.call_count,3)
 def test_dd_failed_stops(self):
  with patch.object(k,'adb',return_value='dd: I/O error\nGSRC_abc=31') as a:
   with self.assertRaisesRegex(SystemExit,'I/O error'):k.readpart('boot')
   a.assert_called_once()
 def test_blank_is_not_success(self):
  with patch.object(k,'adb',return_value=''):
   with self.assertRaises(ConnectionError):k.sh('true')
