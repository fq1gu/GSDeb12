import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import usb_drivers as d

class DriverChecks(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory()
  self.addCleanup(tmp.cleanup)
  self.root=Path(tmp.name)
 def test_legacy_pair(self):
  self.assertEqual(d.missing_in(b'usbvcom.inf USBVCOM_BROM.inf android_winusb.inf', self.root),[])
 def test_missing_preloader(self):
  self.assertEqual(d.missing_in(b'usbvcom_brom.inf android_winusb.inf',self.root),[d.DRIVER])
 def test_empty_driver_store(self):
  self.assertEqual(d.missing_in(b'',self.root),[d.DRIVER,d.GOOGLE])
 def test_check_new_hardware_ids(self):
  path=self.root/'cdc-acm.inf_amd64_mock'/'cdc-acm.inf'
  path.parent.mkdir()
  names='cdc-acm.inf android_winusb.inf'.encode('utf-16le')
  path.write_bytes(b'USB\\VID_0E8D&PID_2000')
  self.assertEqual(d.missing_in(names,self.root),[d.DRIVER])
  path.write_bytes((' '.join(r'USB\VID_0E8D&PID_'+i for i in ['0003','2000','2001'])).encode('utf-16le'))
  self.assertEqual(d.missing_in(names,self.root),[])
 def test_reject_bad_local_cab_before_expansion(self):
  p=self.root/'test.cab'
  p.write_bytes(bytes(129336))
  with patch.object(d.subprocess,'run') as expand,patch.object(d.urllib.request,'urlopen') as net:
   with self.assertRaisesRegex(ValueError,'SHA-256'):d.prepare(self.root,p)
   expand.assert_not_called()
   net.assert_not_called()
 def test_reject_incomplete_download(self):
  with patch.object(d.urllib.request,'urlopen') as net, patch.object(d.subprocess,'run') as expand:
   net.return_value.__enter__.return_value.read.return_value=b'wrong'
   with self.assertRaisesRegex(ValueError,'SHA-256'):d.prepare(self.root,self.root/'absent')
   net.assert_called_once_with(d.URL,timeout=45)
   expand.assert_not_called()
