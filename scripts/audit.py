import hashlib,tarfile,gzip,struct,re,os,shutil,tempfile,sys,json
from pathlib import Path,PurePosixPath
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def audit(path):
 count=size=0;stock_gnutls=False
 seen=set();bad=set();info={}
 usb={'usr/local/bin/'+n:n for n in ('gs-usb.py','gs-direct-start','gs_keys.py')}
 with gzip.open(path,'rb') as raw,tarfile.open(fileobj=raw,mode='r|',bufsize=262144) as t:
  for m in t:
   n=m.name
   require(not n.startswith('/') and '..' not in PurePosixPath(n).parts and not m.isdev() and n not in seen,'Invalid tar entry '+n)
   seen.add(n)
   require(n not in ('etc/gsdeb/usb-host.hex','etc/gs-host.pub'),'Pre-paired image')
   if n in usb:require(m.isfile() and m.uid==m.gid==0 and m.mode=={'gs-direct-start':0o755,'gs-usb.py':0o700,'gs_keys.py':0o600}[usb[n]],'USB image permissions')
   if not m.isfile():continue
   count+=1;size+=m.size
   b=t.extractfile(m).read()
   if n in usb:require(b==(Path(__file__).resolve().parents[1]/'USB'/usb[n]).read_bytes(),'USB image mismatch: '+n)
   if n=='usr/lib/arm-linux-gnueabihf/libgnutls.so.30.34.3':stock_gnutls=hashlib.sha256(b).hexdigest()=='92a33047070dbde21dee6cbbaf8e95e1ea99f41de8528fadc07334b7dde74c1d'
   if re.search(r'(^|/)(\.ssh/|\.bash_history$|\.zsh_history$|\.mozilla/|dropbear_[^/]+_host_key|ssh_host_\w+_key|\.git-credentials|authorized_keys|\.netrc$|\.aws/|NetworkManager/system-connections/)',n):bad.add(n)
   if n.startswith(('home/','root/','usr/local/','etc/gsdeb/')) and re.search(rb'(?i)[a-z]:[\\/]users[\\/][^\\/\s]+|192\.168\.(?!0\.0/16\b)\d{1,3}\.\d{1,3}\b',b):bad.add(n)
   if b'PRIVATE KEY-----' in b or b'ghp_' in b or b'github_pat_' in b:
    if re.search(rb'-----BEGIN (?:OPENSSH |RSA |EC |DSA |ENCRYPTED )?PRIVATE KEY-----\s+[a-zA-Z0-9+/]{40}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{75}',b):bad.add(n)
   if n in ('etc/shadow','etc/gshadow') and any(x.split(b':')[1].strip(b'!*') for x in b.splitlines() if b':' in x):bad.add(n)
   if n.startswith(('etc/','system/','home/')) and n.endswith(('wpa_supplicant.conf','/wifi.conf')):
    if b'network={' in b.replace(b' ',b''):bad.add(n)
   if n in ('etc/machine-id','var/lib/dbus/machine-id') and b.strip():bad.add(n)
   if n in ('usr/local/sbin/gs-config','usr/local/bin/gs-welcome','usr/local/bin/gs-network.py','usr/local/bin/gs-member','etc/debian_version'):
    info[n]=[line[:130] for line in b.decode('utf8','replace').splitlines() if any(x in line for x in ['dropbearkey','ssh-keygen','passwd','password','useradd','12.15','chpasswd'])][:50]
   if n=='usr/local/sbin/gs-config':require(b'dropbearkey' in b and b'chpasswd' in b and b'useradd' in b,'first boot provisioning missing')
   if n=='usr/bin/sudo':require(m.mode&0o4000,'sudo mode')
 for n in ('usr/local/bin/gs-direct-start','usr/local/bin/gs-welcome','etc/gsdeb/ota.pub','etc/shadow','usr/bin/sudo','etc/debian_version'):require(n in seen,'Missing '+n)
 n='usr/lib/arm-linux-gnueabihf/libgnutls.so.30.34.3'
 require(set(usb)<=seen,'USB startup incomplete')
 if n in bad and stock_gnutls:bad.remove(n)
 return dict(files=count,bytes=size,flags=sorted(bad),evidence=info)
if __name__=='__main__':
 if len(sys.argv)!=2:sys.exit('audit.py ROOTFS.tar.gz')
 report=audit(sys.argv[1])
 print(json.dumps(report,indent=2))
 sys.exit(int(bool(report['flags'])))
