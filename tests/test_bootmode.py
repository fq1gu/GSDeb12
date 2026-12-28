import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import wizard as w
class BootMode(unittest.TestCase):
 def test_factory_and_startup(self):
  with patch.object(w.sp,'check_output',return_value=b'List of devices attached\nTEST device\n'):
   for flag,complete,expected in [('4','','Factory Mode'),('0','','Android starting'),('0','1','Android')]:
    with patch.object(w.kit,'adb',side_effect=['','GS700',flag,'',complete]):
     self.assertEqual(w.state(),expected)
 def test_wait_normal(self):
  with patch.object(w,'state',side_effect=['Android starting','Android','Android','TWRP']),patch.object(w,'identify') as ident,patch.object(w.sp,'run') as adb,patch.object(w.time,'sleep'),patch('builtins.input',return_value='') as confirm:
   self.assertTrue(w.wait_recovery())
   confirm.assert_called_once()
   self.assertEqual(ident.call_count,2)
   adb.assert_called_once()
   self.assertEqual(adb.call_args.args[0][-2:],['reboot','recovery'])
 def test_factory_stop(self):
  for states,count in [(['Factory Mode','Android'],0),(['Android','Factory Mode'],0),(['Android','Android','Factory Mode','Android'],1)]:
   with patch.object(w,'state',side_effect=states),patch.object(w,'identify'),patch.object(w.sp,'run') as adb,patch.object(w.time,'sleep'),patch('builtins.input',return_value=''):
    self.assertFalse(w.wait_recovery())
    self.assertEqual(adb.call_count,count)
 def test_cancel(self):
  with patch.object(w,'state',return_value='Android'),patch.object(w,'identify'),patch.object(w.sp,'run') as adb,patch('builtins.input',return_value='0'):
   with self.assertRaises(SystemExit):w.wait_recovery()
   adb.assert_not_called()
 def test_after_flash(self):
  with patch.object(w.kit,'serial','MOCKGS700'),patch.object(w,'state',side_effect=[None,'Android starting','Android','Android',None,'TWRP']),patch.object(w,'identify'),patch.object(w.sp,'run') as adb,patch.object(w.time,'sleep'),patch('builtins.input') as prompt:
   self.assertTrue(w.wait_recovery(True,'MOCKGS700'))
   adb.assert_called_once()
   prompt.assert_not_called()
 def test_spft_log(self):
  done='All command exec done!'
  self.assertFalse(w.confirmed('download',done))
  self.assertFalse(w.confirmed('download','Download Succeeded.'))
  self.assertTrue(w.confirmed('download','Download Succeeded.\n'+done))
  self.assertTrue(w.confirmed('read','Readback Succeeded.\n'+done))
 def test_changed_device(self):
  with patch.object(w.kit,'serial','OTHER'),patch.object(w,'state',return_value='Android'),patch.object(w,'identify'),patch.object(w.sp,'run') as adb:
   with self.assertRaises(SystemExit):w.wait_recovery(True,'MOCKGS700')
   adb.assert_not_called()
