"""Build GSDeb 12 USB from the unmodified 120003 root archive without extracting it."""
import gzip,hashlib,tarfile,shutil,tempfile,sys
from pathlib import Path
src=Path(__file__).resolve().parents[1]
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def record(m,data):
 m.size=len(data)
 return m.tobuf(tarfile.GNU_FORMAT)+data+bytes(-len(data)%512)
def embed(base,dest):
 if sha(base)!='37a06d02f4b3ec17b24afda062602e4ccd0584fa885bc2fd1d3722aaaa3ffc3f':
  raise ValueError('Expected original GSDeb 120003 rootfs from installer 2.0.6')
 if dest.exists():raise FileExistsError(dest)
 d=src/'USB'
 with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
  raw=Path(tmp)/'original.tar'
  built=Path(tmp)/'root.gz'
  with gzip.open(base,'rb') as f,raw.open('xb') as g:shutil.copyfileobj(f,g,1024*1024)
  with tarfile.open(raw,'r:') as t:
   m=t.getmember('usr/local/bin/gs-direct-start')
   end=t.offset
   if m.offset_data!=m.offset+512 or m.pax_headers:raise ValueError('start header')
  old_size=m.size
  new=record(m,(d/'gs-direct-start').read_bytes())
  if len(new)!=512+((old_size+511)//512)*512:raise ValueError('Unexpected start size')
  changed=Path(tmp)/'updated.tar'
  with raw.open('rb') as f,changed.open('xb') as g:
   def transfer(stop):
    while f.tell()<stop:
     buf=f.read(min(stop-f.tell(),1024*1024))
     if not buf:raise EOFError
     g.write(buf)
   transfer(m.offset)
   g.write(new)
   f.seek(len(new),1)
   transfer(end)
   for n in ('gs-usb.py','gs_keys.py'):
    added=tarfile.TarInfo('usr/local/bin/'+n)
    added.mode=0o700 if n=='gs-usb.py' else 0o600
    added.uid=added.gid=0
    added.uname=added.gname='root'
    added.mtime=int(m.mtime)
    g.write(record(added,(d/n).read_bytes()))
   g.write(bytes(1024))
   g.write(bytes(-g.tell()%10240))
  raw.unlink()
  with changed.open('rb') as f,built.open('xb') as output,gzip.GzipFile(filename='',fileobj=output,mode='wb',compresslevel=5,mtime=0) as g:
   shutil.copyfileobj(f,g,1024*1024)
  expected=next(row.split()[0] for row in (src/'release/FILES.sha256').read_text('ascii').splitlines() if row.endswith('  05-microSD/GSDeb12-root.tar.gz'))
  if sha(built)!=expected:raise ValueError('Archive differs from release. Check sources and Python/zlib versions.')
  with built.open('rb') as f,dest.open('xb') as g:shutil.copyfileobj(f,g,1024*1024)
 print(sha(dest))
if __name__=='__main__':
 if len(sys.argv)!=3:sys.exit('embed_usb.py ORIGINAL_120003_ROOT_TAR_GZ NEW_ROOT_TAR_GZ')
 embed(*map(Path,sys.argv[1:]))
