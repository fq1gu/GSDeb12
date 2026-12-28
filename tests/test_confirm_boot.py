"""Regression tests for step 6. No physical tablet commands."""
import sys,unittest,contextlib,io
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard as w
k=w.kit

class ConfirmBoot(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  self.out=self.enterContext(contextlib.redirect_stdout(io.StringIO()))
  for key,val in [('serial','MOCKGS700'),('tmp','/tmp/test'),('writing',None),('operation',''),('verified',[])]:
   patch.object(k,key,val,create=True).start()
  self.stage=patch.object(k,'stage_image',return_value='hash').start()
  self.local=patch.object(k,'digest',return_value='hash').start()
  self.ram=patch.object(k,'ram_hash',return_value='hash').start()
  self.card=patch.object(k,'check_card',return_value='cid').start()
  self.power=patch.object(k,'power').start()
  self.write=patch.object(k,'sh').start()
  self.read=patch.object(k,'readpart',return_value='hash').start()
  patch.object(k,'adb',side_effect=AssertionError('unexpected adb')).start()
 def install(self,lines):
  with patch('builtins.input',side_effect=lines):
   k.flash('boot',Path('boot.img'),'GSDEB12',cid='cid')
 def test_blank_then_typo_then_correct(self):
  self.install(['','    ','gsdeb12','GSDEB21','ПЫВУИ12','GSDEB12'])
  self.assertIn('Пустой ввод',self.out.getvalue())
  self.assertIn('Код не совпал',self.out.getvalue())
  self.assertNotIn('GSDEB21',self.out.getvalue())
  for m in (self.stage,self.local,self.ram,self.power,self.card,self.write,self.read):m.assert_called_once()
  self.assertEqual(k.verified,['boot'])
 def test_zero_cancels(self):
  with self.assertRaises(SystemExit):self.install(['','GSDEB','0','GSDEB12'])
  self.write.assert_not_called()
  self.assertIsNone(k.writing)
 def test_eof_does_not_confirm(self):
  with self.assertRaises(SystemExit):self.install(['',EOFError()])
  self.write.assert_not_called()
 def test_changed_card(self):
  self.card.return_value='other'
  with self.assertRaises(SystemExit):self.install(['','GSDEB12'])
  self.write.assert_not_called()
 def test_changed_image(self):
  self.ram.return_value='changed'
  with self.assertRaises(SystemExit):self.install(['bad','GSDEB12'])
  self.write.assert_not_called()
 def test_charge_after_confirmation(self):
  self.power.side_effect=SystemExit('low')
  with self.assertRaises(SystemExit):self.install(['bad','GSDEB12'])
  self.write.assert_not_called()
 def test_never_retry_uncertain_write(self):
  self.write.side_effect=ConnectionError('lost')
  with self.assertRaises(ConnectionError):self.install(['','GSDEB12','GSDEB12'])
  self.write.assert_called_once()
  self.assertEqual(k.writing,'boot')
 def test_restore_still_requires_its_own_code(self):
  for part,code in [('boot','RESTORE'),('recovery','STOCK-RECOVERY')]:
   with patch('builtins.input',side_effect=['GSDEB12',code]),self.assertRaises(SystemExit):
    k.flash(part,Path('stock.img'),code)
  self.write.assert_not_called()
