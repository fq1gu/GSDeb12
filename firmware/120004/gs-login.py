"""Owner-side switcher. Every additional desktop has its own X server and UID."""
import json,os,subprocess,secrets,tempfile,time,threading
from pathlib import Path
import gi
gi.require_version('GdkX11','3.0')
from gi.repository import Gtk,Gdk,GLib,GdkX11

class Switcher:
 def __init__(self,s):
  self.s=s
  self.live={}
  self.current=None
  self.selected=None
  self.busy=False
  self.epoch=0
  self.secret=''
  self.fail_until=0
  self.admin=['/usr/local/bin/sudo','-n','/usr/local/sbin/gs-config']
  self.button=s['btn']('  Пользователи  ',self.open)
  self.button.set_halign(Gtk.Align.END);self.button.set_valign(Gtk.Align.START)
  self.button.set_margin_top(12);self.button.set_margin_end(12)
  self.button.set_size_request(-1,46)
  s['overlay'].add_overlay(self.button)
  self.window=s['popup']('GS • Пользователи')
  self.window.set_name('keyguard')
  box=s['box'](gap=10,pad=18)
  self.window.add(box)
  bar=s['box'](False)
  s['add'](box,bar)
  s['add'](bar,s['label']('Вход в систему','title'),True)
  s['add'](bar,s['btn']('   Назад   ',self.back))
  self.notice=s['label']('','small',.5)
  self.notice.set_line_wrap(True)
  s['add'](box,self.notice)
  self.sc=Gtk.ScrolledWindow()
  self.sc.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
  self.list=s['box']()
  self.sc.add(self.list)
  s['add'](box,self.sc,True)
  self.form=s['box']()
  s['add'](box,self.form)
  self.mask=s['label']('','title',.5)
  s['add'](self.form,self.mask)
  self.enter=s['btn']('Войти',self.submit,True)
  self.enter.set_size_request(-1,46);s['add'](self.form,self.enter)
  self.enter.set_sensitive(False)
  GLib.timeout_add(800,self.check)
 def resize(self):
  w,h=self.s['W'],self.s['H']
  self.window.resize(w,h);self.window.move(0,0)
  for guest in self.live.values():
   guest['host'].resize(w,h);guest['host'].move(0,0)
 def reset(self):
  self.secret='';self.selected=None;self.mask.set_text('')
  self.window.hide();self.s['kb'].hide()
  self.epoch+=1
  if self.current:
   self.current['host'].hide()
   self.current=None
 def back(self):
  if self.selected:self.open()
  else:self.reset()
 def open(self):
  if self.busy:return
  self.reset();self.resize()
  for w in self.list.get_children():w.destroy()
  self.window.show_all();self.form.hide()
  self.notice.set_text('Загрузка пользователей…')
  self.window.get_window().raise_()
  def status():
   try:info=json.loads(subprocess.check_output(self.admin+['status'],timeout=6))
   except Exception:info=None
   GLib.idle_add(self.populate,info)
  threading.Thread(target=status,daemon=True).start()
 def populate(self,info):
  if not self.window.get_visible():return False
  for w in self.list.get_children():w.destroy()
  if info is None:self.notice.set_text('Не удалось получить список.');return False
  rows=info.get('people',[])
  self.notice.set_text(('Владелец защищён PIN.' if info['pin'] else 'У владельца вход по свайпу. Для защиты задайте PIN.') if rows else 'Добавьте пользователя в настройках → Пользователи.')
  for login,name,face in [('alpine','Владелец',None)]+rows:
   b=self.s['btn']('',lambda user=login,title=name:self.choose(user,title))
   b.remove(b.get_child())
   line=self.s['box'](False,14,7)
   img=Gtk.Image.new_from_file('/usr/share/icons/Adwaita/48x48/legacy/face-'+face+'.png') if face else Gtk.Image.new_from_icon_name('user-home',Gtk.IconSize.DIALOG)
   self.s['add'](line,img)
   caption=self.s['label'](name+'   ·   '+login+('   ·   открыт' if login in self.live else ''))
   caption.set_ellipsize(3)
   self.s['add'](line,caption,True)
   b.add(line);self.s['add'](self.list,b)
  self.list.show_all()
  return False
 def choose(self,login,title):
  if login=='alpine':self.reset();return
  self.selected=login;self.secret=''
  self.notice.set_text(title+'   ·   Введите пароль')
  self.sc.hide();self.form.show_all()
  self.enter.set_sensitive(False)
  self.s['kb'].show_all()
  self.s['kb'].move(0,self.s['H']-242)
  self.s['kb'].get_window().raise_()
 def key(self,ch):
  if self.busy:return
  if ch=='Return':self.submit();return
  if ch=='BackSpace':self.secret=self.secret[:-1]
  elif len(ch)==1:self.secret=(self.secret+ch)[:100]
  self.mask.set_text('•'*min(20,len(self.secret)))
  self.enter.set_sensitive(bool(self.secret))
 def host(self,user):
  s=self.s
  win=s['popup']('GS • '+user)
  box=s['box'](gap=0)
  win.add(box)
  bar=s['box'](False,6,3)
  s['add'](box,bar)
  text=s['label']('  '+user);text.set_ellipsize(3)
  s['add'](bar,text,True)
  s['add'](bar,s['btn'](' Клавиатура ',lambda:self.toggle_keys(user)))
  s['add'](bar,s['btn'](' Блокировка ',s['lock_now']))
  s['add'](bar,s['btn'](' Выход ',lambda:self.confirm(user,bar)))
  for child in bar.get_children():child.set_size_request(-1,42)
  area=Gtk.DrawingArea();s['add'](box,area,True)
  win.set_default_size(s['W'],s['H']);win.move(0,0)
  box.show_all();win.realize();area.realize()
  rect=Gdk.Rectangle();rect.width=s['W'];rect.height=s['H'];win.size_allocate(rect)
  return dict(host=win,area=area)
 def confirm(self,user,bar):
  b=bar.get_children()[-1]
  if b.get_label()=='Выйти сейчас':
   self.s['lock_now']();self.close(user)
  else:
   b.set_label('Выйти сейчас')
   GLib.timeout_add(3500,lambda:b.set_label(' Выход '))
 def toggle_keys(self,user):
  if user not in self.live:return
  g=self.live[user]
  env=dict(os.environ,DISPLAY=g['display'],XAUTHORITY=g['auth'])
  subprocess.Popen(['/usr/bin/python3','-I','-c',"""import ctypes as c
x=c.CDLL('libX11.so.6');x.XOpenDisplay.restype=c.c_void_p
d=c.c_void_p(x.XOpenDisplay(None))
if d:
 x.XChangeProperty(d,x.XDefaultRootWindow(d),x.XInternAtom(d,b'_GS_KEYS',0),31,8,0,b'1',1)
 x.XCloseDisplay(d)"""],env=env)
 def submit(self):
  if not self.selected or not self.secret or self.busy:return
  if time.monotonic()<self.fail_until:self.notice.set_text('Подождите несколько секунд.');return
  login=self.selected;epoch=self.epoch
  existing=login in self.live
  g=self.live.get(login) or self.host(login)
  xid=g['area'].get_window().get_xid()
  self.busy=True;self.enter.set_sensitive(False)
  self.notice.set_text('Проверка пароля…')
  payload=dict(login=login,action='resume' if existing else 'session',passphrase=self.secret)
  self.secret='';self.mask.set_text('')
  width,height=self.s['W'],self.s['H']-48
  def start():
   try:
    if not existing:
     num=next(i for i in range(20,50) if not Path('/tmp/.X11-unix/X'+str(i)).exists() and not Path('/tmp/.X'+str(i)+'-lock').exists())
     display=':'+str(num)
     token=secrets.token_hex(16)
     folder=tempfile.TemporaryDirectory(dir=os.environ['XDG_RUNTIME_DIR'])
     auth=folder.name+'/auth';Path(auth).touch(mode=0o600)
     g.update(display=display,auth=auth,folder=folder)
     subprocess.run(['xauth','-q','-f',auth],input=('add '+display+' . '+token+'\n').encode(),check=True)
     g['server']=subprocess.Popen(['Xephyr',display,'-auth',auth,'-nolisten','tcp','-noreset','-no-host-grab','-resizeable','-extension','GLX','-parent',str(xid),'-screen',f'{width}x{height}'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
     for _ in range(50):
      if g['server'].poll() is not None:raise RuntimeError('Xephyr')
      if Path('/tmp/.X11-unix/X'+str(num)).is_socket():break
      time.sleep(.08)
     time.sleep(.25)
     payload.update(display=display,token=token)
    if existing:
     ok=subprocess.run(self.admin+['apply'],input=json.dumps(payload).encode(),stdout=subprocess.DEVNULL,timeout=12).returncode==0
    else:
     p=g['session']=subprocess.Popen(self.admin+['apply'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
     p.stdin.write(json.dumps(payload).encode());p.stdin.close()
     import select
     ok=bool(select.select([p.stdout],[],[],18)[0]) and p.stdout.readline().strip()==b'GS_MEMBER_READY'
    GLib.idle_add(self.result,login,g,existing,epoch,ok)
   except Exception as e:
    print('session:',type(e).__name__,flush=True)
    GLib.idle_add(self.result,login,g,existing,epoch,False)
  threading.Thread(target=start,daemon=True).start()
 def result(self,login,g,existing,epoch,ok):
  self.busy=False
  if not ok:
   if not existing:self.dispose(g)
   self.fail_until=time.monotonic()+2
   self.notice.set_text('Вход не выполнен. Проверьте пароль и повторите.')
   self.s['chime']('error')
   return False
  self.live[login]=g
  if epoch!=self.epoch or self.s['dark'].exists():return False
  self.reset()
  self.current=g
  g['host'].show_all();self.resize();g['host'].get_window().raise_()
  self.s['chime']('unlock')
  return False
 def dispose(self,g):
  if 'server' in g and g['server'].poll() is None:g['server'].terminate()
  g['host'].destroy()
  if 'folder' in g:g['folder'].cleanup()
 def close(self,login):
  if login in self.live:self.dispose(self.live.pop(login))
 def check(self):
  for login,g in list(self.live.items()):
   if g['server'].poll() is not None or g['session'].poll() is not None:
    if self.current is g:self.s['lock_now']()
    self.close(login)
  return True
