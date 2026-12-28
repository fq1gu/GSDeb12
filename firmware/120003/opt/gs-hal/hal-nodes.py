from board_probe import node,system
import os
from pathlib import Path
for name,cls,gid in [('FM50AF','actuatordrv',29000),('kd_camera_flashlight','flashlightdrv',29000),('devmap','devmap',29001)]:
 if Path('/sys/class',cls,name,'dev').exists():
  p=system(name,cls+'/'+name)
  os.chown(p,0,gid)
  os.chmod(p,0o660)
if Path('/sys/class/MTK_SMI/MTK_SMI/dev').exists():
 p=system('MTK_SMI','MTK_SMI/MTK_SMI')
 os.chown(p,0,29000)
 os.chmod(p,0o660)
for name in ['eac','ebc','ashmem','binder','ion','kd_camera_hw','camera-sysram','camera-isp','camera-pipemgr']:
 if name in ['eac','ebc','ashmem','binder','ion']:
  n=system(name,'misc/'+name)
 else:
  major=next(int(s.split()[0]) for s in Path('/proc/devices').read_text().splitlines() if s.endswith(' '+name))
  assert Path('/sys/dev/char/%d:0'%major).exists()
  n=node(name,major,0)
 os.chown(n,0,29000)
 os.chmod(n,0o660)
