from pathlib import Path
import sys,hashlib,shutil
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
src=Path(__file__).resolve().parents[1]
def assemble(base,out):
 manifest=src/'release/FILES.sha256'
 jobs=[]
 for row in manifest.read_text('ascii').splitlines():
  h,n=row.split('  ',1)
  if Path(n).anchor or '..' in Path(n).parts or ':' in n:raise ValueError(n)
  p=src/n if (src/n).is_file() else base/n
  if not p.is_file() or digest(p)!=h:raise ValueError('Missing or changed: '+n)
  jobs.append((p,n,h))
 out.mkdir(exist_ok=False)
 for p,n,h in jobs:
  q=out/n
  q.parent.mkdir(exist_ok=True,parents=True)
  shutil.copyfile(p,q)
  if digest(q)!=h:raise IOError(n)
 shutil.copyfile(manifest,out/'SHA256SUMS')
 (out/'scripts/bundle.sha256').write_bytes((digest(manifest)).encode())
if __name__=='__main__':
 if len(sys.argv)!=3:sys.exit('assemble.py INPUT_BUNDLE NEW_DIRECTORY')
 assemble(*map(Path,sys.argv[1:]))
