"""Regression coverage for menu 1 -> 1 -> 1 -> 0. No hardware commands."""
import sys,os,io,unittest,contextlib,tempfile,shlex
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
import wizard as w,runner
import test_android_shell as compat
k=w.kit
# Layout of the supported GS700, with tabs and leading whitespace.
layout="""Part_Name Size StartAddr Type MapTo Region
 pro_info   0x300000 0x100000 2 /dev/block/mmcblk0 USER
nvram 0x500000 0x400000 2 /dev/block/mmcblk0 USER
protect_f 0xa00000 0x900000 2 /dev/block/mmcblk0p2 USER
protect_s 0xa00000 0x1300000 2 /dev/block/mmcblk0p3 USER
bootimg\t0x1000000 0x1d80000 2 /dev/block/mmcblk0 USER
recovery 0x1000000 0x2d80000 2 /dev/block/mmcblk0 USER"""
class Menu(unittest.TestCase):
 def setUp(self):
  self.addCleanup(patch.stopall)
  patch.object(k,'serial','MOCKGS700').start()
  patch.object(k,'su',False,create=True).start()
  patch.object(w,'stage',w.stage).start()
  patch.object(runner,'en',False).start()
 def test_real_android_menu_with_legacy_shell(self):
  self.check_menu('1')
 def test_english_menu(self):
  self.check_menu('2')
 def check_menu(self,lang):
  helper=compat.LegacyShell()
  data={'/sys/class/block/mmcblk0/size':'7534592','/proc/dumchar_info':layout,
        '/sys/class/block/mmcblk0/device/cid':'1'*32,'/sys/class/power_supply/battery/capacity':'68'}
  props={'getprop ro.twrp.version':'','getprop ro.product.model':'GS700','getprop sys.boot_completed':'1',
    'cat /sys/class/BOOT/BOOT/boot/boot_mode 2>/dev/null':'0','ps':'init',
    'getprop ro.build.display.id':'MT8127_Q721H2C15.2014110802','cat /sys/class/power_supply/battery/capacity':'68'}
  def shell(method,cmd):
   self.assertEqual(method,'shell')
   if cmd in props:return props[cmd]
   for path,value in data.items():
    if cmd.startswith('( cat '+path+' )'):
     return helper.local(method,cmd.replace('cat '+path,'echo '+shlex.quote(value),1))
   self.fail('unexpected ADB request '+cmd)
  def query(args,**kw):
   if args==[k.ADB,'devices']:return b'List of devices attached\nTEST device\n'
   self.assertEqual(args[0],'tasklist.exe')
   return b''
  out=io.StringIO()
  with patch.object(sys,'argv',['runner.py','','']),patch('builtins.input',side_effect=[lang,'1','1','0']) as prompts,patch.object(runner,'verify_manifest'),patch.object(runner,'missing',return_value=[]),patch.object(w,'run_once',side_effect=w.main),patch.object(w,'checkfiles'),patch.object(w.sp,'check_output',side_effect=query),patch.object(w.sp,'run',wraps=w.sp.run) as programs,patch.object(k,'adb',side_effect=shell),patch.object(w,'spft') as spft,contextlib.redirect_stdout(out):
   with self.assertRaises(w.Cancelled):runner.run()
   self.assertEqual(len(prompts.call_args_list),4)
   self.assertIn('Для резервной копии и установки TWRP',prompts.call_args.args[0])
   self.assertIn('[3/7]',out.getvalue())
   self.assertIn('GS700 • Android',out.getvalue())
   spft.assert_not_called()
   self.assertTrue(all(call.args[0][0]==str(compat.bash) for call in programs.call_args_list))
 def test_no_poweroff_on_cancel_or_typo(self):
  for answer in ['0','no','stop','1']:
   with patch('builtins.input',return_value=answer),patch.object(w.sp,'run') as run:
    with self.assertRaises(w.Cancelled):w.stop_android('test')
    run.assert_not_called()
 def test_changed_device_before_poweroff(self):
  with patch('builtins.input',return_value=''),patch.object(w,'transition',return_value='Android'),patch.object(w,'device_tag',return_value='different'),patch.object(w.sp,'run') as run:
   with self.assertRaises(SystemExit):w.stop_android('first')
   run.assert_not_called()
 def test_strict_partition_map(self):
  w.validate_layout(layout)
  for wrong in ('0x300000','0x900000','0x1300000','0x1d80000','0x2d80000','0x400000','mmcblk0p2','mmcblk0p3','USER'):
   with self.assertRaises(SystemExit):w.validate_layout(layout.replace(wrong,'invalid'))
  for extra in ('\nnvdata x','\nbootimg x'):
   with self.assertRaises(SystemExit):w.validate_layout(layout+extra)
 def test_tag_changes_with_emmc(self):
  with patch.object(k,'sh',side_effect=['1'*32,'2'*32,'bad']):
   first=w.device_tag()
   self.assertNotEqual(first,w.device_tag())
   with self.assertRaises(SystemExit):w.device_tag()
 def test_foreign_backup_refused(self):
  with tempfile.TemporaryDirectory() as d,contextlib.chdir(d):
   p=Path('04-Backup/Readback/sample')
   p.mkdir(parents=True)
   (p/'read.log').write_text('Readback Succeeded.\nAll command exec done!')
   with patch.object(w,'complete_files',return_value={'boot1.img'}),patch.object(w,'verify_copies') as verify:
    self.assertIsNone(w.check_readback('my-device'))
    (p/'device.sha256').write_text('other-device')
    self.assertIsNone(w.check_readback('my-device'))
    verify.assert_not_called()
    self.assertEqual(w.check_readback('other-device'),p)
    verify.assert_called_once()
