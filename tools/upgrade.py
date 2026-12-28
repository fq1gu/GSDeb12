from pathlib import Path
import shutil, tempfile, sys
from assemble import assemble,src
from embed_usb import embed,sha

def upgrade(base, dest):
    base, dest = base.resolve(), dest.resolve()
    if dest.exists() or dest.is_relative_to(base) or dest.is_relative_to(src):
        raise ValueError("Choose a new directory outside the installer and source trees")
    if not dest.parent.is_dir():
        raise ValueError("Create the parent folder first")
    root = '05-microSD/GSDeb12-root.tar.gz'
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp = Path(tmp)
        components = tmp/'parts'
        for row in (src/'release/FILES.sha256').read_text('ascii').splitlines():
            h, name = row.split('  ',1)
            if Path(name).anchor or '..' in Path(name).parts or ':' in name:
                raise ValueError(name)
            if (src/name).is_file() or name == root:
                continue
            if not (base/name).is_file() or sha(base/name)!=h:
                raise ValueError('Missing or changed component: '+name)
            item = components/name
            item.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(base/name,item)
        (components/root).parent.mkdir(parents=True,exist_ok=True)
        print("Building the USB root filesystem. Keep this window open.",flush=True)
        embed(base/root,components/root)
        print("Verifying all installer components...",flush=True)
        assemble(components,tmp/'installer')
        if dest.exists():
            raise FileExistsError(dest)
        (tmp/'installer').rename(dest)
    print("OK:",dest)

if __name__=='__main__':
    if len(sys.argv)!=3:
        sys.exit('upgrade.py ORIGINAL_2.0.6_FOLDER NEW_2.0.7_FOLDER')
    upgrade(*map(Path,sys.argv[1:]))
