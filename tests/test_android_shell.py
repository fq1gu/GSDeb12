"""Run the actual GS700 shell wrapper with printf unavailable. No USB."""
import os,shutil,subprocess,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard
k=wizard.kit
bash=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Git/bin/bash.exe'
if not bash.exists():bash=shutil.which('bash')
class LegacyShell(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  patch.object(k,'su',False,create=True).start()
  patch.object(k,'adb',side_effect=self.local).start()
 def local(self,method,cmd):
  self.assertEqual(method,'shell')
  self.assertTrue(bash,'Install Git for Windows to test shell compatibility')
  # Remove both the builtin and external commands, as on Android /system/bin/sh.
  pre='enable -n printf || exit 99; PATH=/nonexistent; command -v printf && exit 98; '
  r=subprocess.run([str(bash),'--noprofile','--norc','--posix','-c',pre+cmd],
                   capture_output=True,timeout=10,env={i:v for i,v in os.environ.items() if i not in ('BASH_ENV','ENV')})
  self.assertNotIn(r.returncode,(98,99))
  return (r.stdout+r.stderr).decode().replace('\r','').strip()
 def test_android_size(self):
  self.assertEqual(k.sh('echo 7534592'),'7534592')
 def test_multiline_and_no_newline(self):
  self.assertEqual(k.sh('echo first; echo -n last'),'first\nlast')
 def test_success_without_output(self):
  self.assertEqual(k.sh(':'),'')
 def test_error_after_output(self):
  with self.assertRaisesRegex(SystemExit,'rc=31.*read error'):
   k.sh('echo read error >&2; exit 31')
 def test_missing_utility(self):
  with self.assertRaisesRegex(SystemExit,'rc=127'):
   k.sh('gs_nonexistent')
 def test_bad_trailer(self):
  with patch.object(k.secrets,'token_hex',return_value='abc'):
   for reply in ['7534592','7534592\nGSRC_abc=', 'GSRC_abc=0\ntrailing error','GSRC_abc=256','7534592GSRC_abc=0','GSRC_abc=31\nGSRC_abc=0']:
    with self.subTest(reply=reply),patch.object(k,'adb',return_value=reply):
     with self.assertRaises(k.TransportError):k.sh(':')
