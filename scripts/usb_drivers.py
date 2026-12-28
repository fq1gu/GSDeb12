"""Install a verified Microsoft Update driver only when requested by the user."""
from pathlib import Path
import hashlib, os, re, subprocess, urllib.request

URL = 'https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2016/07/20896845_fdc6bb5aa9a9bac99adf85d931d6c21d1130a96e.cab'
SHA = 'ce72e97c07582ad41debfaeee6f6284ecd28285df5f9caa05193653fb236561f'
DRIVER = 'cdc-acm.inf'
GOOGLE = 'Google/usb_driver/android_winusb.inf'
SYS = Path(os.environ.get('SystemRoot', r'C:\Windows'))/'System32'

def compatible(path):
    try:
        inf=path.read_bytes().replace(b'\0',b'').lower()
        return all(b'usb\\vid_0e8d&pid_'+i in inf for i in (b'0003',b'2000',b'2001'))
    except OSError:
        return False

def missing_in(output,store):
    names=set(re.findall(rb'[a-z0-9_.-]+\.inf\b',output.lower().replace(b'\0',b'')))
    todo=[]
    old={b'usbvcom.inf',b'usbvcom_brom.inf'} <= names
    if not old and not (b'cdc-acm.inf' in names and any(compatible(p) for p in store.glob('cdc-acm.inf_*/cdc-acm.inf'))):
        todo.append(DRIVER)
    if b'android_winusb.inf' not in names:
        todo.append(GOOGLE)
    return todo

def prepare(folder, local):
    if local.is_file():
        with local.open('rb') as f:
            data=f.read(129337)
    else:
        with urllib.request.urlopen(URL,timeout=45) as f:
            data=f.read(129337)
    if len(data)!=129336 or hashlib.sha256(data).hexdigest()!=SHA:
        raise ValueError('MediaTek CAB: SHA-256 mismatch. Installation stopped.')
    cab=folder/'mtk.cab'
    cab.write_bytes(data)
    subprocess.run([str(SYS/'expand.exe'),'-F:*',str(cab),str(folder)],check=True,timeout=40,capture_output=True)
    inf=folder/DRIVER
    if not compatible(inf) or not all((folder/n).is_file() for n in ('cdc-acm.cat','x64/usb2ser.sys','x86/usb2ser.sys')):
        raise ValueError('MediaTek CAB: incomplete driver')
    return inf
