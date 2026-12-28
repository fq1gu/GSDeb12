"""Ed25519 through OpenSSL 3. Windows stores only the DPAPI-protected seed."""
import ctypes as c
import os,sys,secrets
from pathlib import Path
from ctypes import c_void_p as P,c_char_p as S,c_size_t as N,c_int as I,byref

def _library():
 if sys.platform!='win32':return c.CDLL('libcrypto.so.3')
 root=Path(sys.executable).resolve().parent
 for dll in (root/'libcrypto-3.dll',root/'DLLs/libcrypto-3.dll',Path(sys.base_prefix)/'DLLs/libcrypto-3.dll'):
  if dll.is_file():return c.CDLL(str(dll))
 raise RuntimeError('OpenSSL 3 not found')
lib=_library()
def api(name,ret,*args):
 f=getattr(lib,name)
 f.restype=ret
 f.argtypes=args
 return f
raw_private=api('EVP_PKEY_new_raw_private_key_ex',P,P,S,S,P,N)
raw_public=api('EVP_PKEY_new_raw_public_key_ex',P,P,S,S,P,N)
to_public=api('EVP_PKEY_get_raw_public_key',I,P,P,P)
free=api('EVP_PKEY_free',None,P)
newctx=api('EVP_MD_CTX_new',P)
freectx=api('EVP_MD_CTX_free',None,P)
signinit=api('EVP_DigestSignInit',I,P,P,P,P,P)
verifyinit=api('EVP_DigestVerifyInit',I,P,P,P,P,P)
_sign=api('EVP_DigestSign',I,P,P,P,P,N)
_verify=api('EVP_DigestVerify',I,P,P,N,P,N)
def check(v):
 if not v:raise RuntimeError('USB key operation failed')
def private(seed):
 check(len(seed)==32)
 key=raw_private(None,b'ED25519',None,seed,32)
 check(key)
 return key
def public(seed):
 key=private(seed)
 try:
  buf=c.create_string_buffer(32)
  size=N(32)
  check(to_public(key,buf,byref(size))==1 and size.value==32)
  return buf.raw
 finally:free(key)
def sign(seed,data):
 key=private(seed)
 ctx=newctx()
 try:
  buf=c.create_string_buffer(64)
  size=N(64)
  check(ctx and signinit(ctx,None,None,None,key)==1)
  check(_sign(ctx,buf,byref(size),data,len(data))==1 and size.value==64)
  return buf.raw
 finally:
  freectx(ctx)
  free(key)
def verify(pub,data,sig):
 if len(pub)!=32 or len(sig)!=64:return False
 key=raw_public(None,b'ED25519',None,pub,32)
 check(key)
 ctx=newctx()
 try:
  check(ctx and verifyinit(ctx,None,None,None,key)==1)
  return _verify(ctx,sig,64,data,len(data))==1
 finally:
  freectx(ctx)
  free(key)
def message(challenge,cmd):
 check(len(challenge)==32 and 0<len(cmd)<=4000)
 return b'GS700-USB-v1\0'+challenge+cmd
def protect(data,unseal=False):
 class Blob(c.Structure):
  _fields_=[('size',c.c_uint32),('data',P)]
 raw=c.create_string_buffer(data)
 inp=Blob(len(data),c.cast(raw,P))
 out=Blob()
 dll=c.WinDLL('crypt32',use_last_error=True)
 fn=dll.CryptUnprotectData if unseal else dll.CryptProtectData
 if not fn(byref(inp),None,None,None,None,1,byref(out)):
  raise c.WinError(c.get_last_error())
 try:return c.string_at(out.data,out.size)
 finally:
  c.memset(out.data,0,out.size)
  c.windll.kernel32.LocalFree(P(out.data))
def seed_path():
 return Path(os.environ['LOCALAPPDATA'])/'GSDeb12'/'usb-v1.dpapi'
def load(create=False):
 path=seed_path()
 if create and not path.exists():
  path.parent.mkdir(parents=True,exist_ok=True)
  tmp=path.with_name(secrets.token_hex(16)+'.tmp')
  seed=secrets.token_bytes(32)
  blob=protect(seed)
  check(protect(blob,True)==seed)
  with tmp.open('xb') as f:
   f.write(blob)
   f.flush()
   os.fsync(f.fileno())
  try:tmp.rename(path)
  finally:tmp.unlink(missing_ok=True)
 if not path.is_file():raise RuntimeError('Нет ключа USB. Войдите в профиль Windows, из которого устанавливали GSDeb.')
 seed=protect(path.read_bytes(),True)
 check(len(seed)==32)
 return seed
def host_id(create=False):
 seed=load(create)
 pub=public(seed)
 msg=message(secrets.token_bytes(32),b'probe')
 check(verify(pub,msg,sign(seed,msg)))
 return pub.hex()
