#!/usr/bin/python3
import time,os,subprocess,ctypes as C,sys,datetime
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
from gi.repository import Gtk,Gdk,GLib,Gio
home=Path.home()
member='--member' in sys.argv
switcher=None
runtime=Path(os.environ['XDG_RUNTIME_DIR']) if member else Path('/run/user/25002')
screen=Gdk.Screen.get_default()
css=Gtk.CssProvider()
Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme',True)
css.load_from_data(b"""
button {min-width:0;min-height:0;padding:5px;font-size:15px;}
#keyboard button {font-size:17px;padding:3px;}
#shade {border:1px solid alpha(@theme_fg_color,0.21);}
#big {font-size:78px;font-weight:300;}
#title {font-size:20px;font-weight:bold;}
#small {font-size:15px;opacity:0.80;}
#keyguard, #lockcard {background:#06475b;}
#keyguard label, #keyguard image {color:white;}
#keyguard button label {color:@theme_fg_color;}
#lockhint {font-size:17px;font-weight:500;}
#quick {font-size:14px;padding:4px;}
#quick image {margin-bottom:4px;}
""")
Gtk.StyleContext.add_provider_for_screen(screen,css,700)
def popup(name):
 w=Gtk.Window(type=Gtk.WindowType.POPUP)
 w.set_title(name)
 w.set_accept_focus(False)
 w.set_keep_above(True)
 return w
def box(vertical=True,gap=7,pad=0):
 b=Gtk.Box(orientation=int(vertical),spacing=gap)
 b.set_border_width(pad)
 return b
def btn(title,action,accent=False):
 b=Gtk.Button(label=title)
 b.set_can_focus(False)
 b.connect('clicked',lambda *_:action())
 if accent:b.get_style_context().add_class('suggested-action')
 return b
def label(text,name='',x=0):
 l=Gtk.Label(label=text,xalign=x)
 if name:l.set_name(name)
 return l
def add(b,w,expand=False):b.pack_start(w,expand,True,0)
animations={}
def cancel(widget):
 active=animations.pop(widget,None)
 if active:
  widget.remove_tick_callback(active[0])
  GLib.source_remove(active[1])
def animate(widget,start,end,duration,draw,finish=lambda:None):
 cancel(widget)
 t0=GLib.get_monotonic_time()
 last=start
 def frame(_,clock):
  nonlocal last
  f=min(1,max(0,(clock.get_frame_time()-t0)/(duration*1000000)))
  value=round(start+(end-start)*(1-(1-f)**2))
  if value!=last:draw(value);last=value
  if f<1:return True
  GLib.source_remove(animations.pop(widget)[1])
  finish()
  return False
 def overdue():
  widget.remove_tick_callback(animations.pop(widget)[0])
  draw(end)
  finish()
  return False
 draw(start)
 animations[widget]=(widget.add_tick_callback(frame),GLib.timeout_add(round(duration*1000)+75,overdue))
def close_shade():
 if shade.get_visible():
  x,y=shade.get_position()
  animate(shade,y,-shade.get_size()[1],.17,lambda top:shade.get_window().move(x,top),shade.hide)
def launch(cmd):
 close_shade()
 subprocess.Popen(cmd.split())
def position(*_):
 global W,H,settle,start
 if settle:GLib.source_remove(settle);settle=0
 start=None
 cancel(stage)
 W,H=screen.get_width(),screen.get_height()
 if switcher:switcher.resize()
 if edge:edge.resize()
 for win,x,y,width,height in [(shade,(W-min(W,600))//2,0,min(W,600),min(H-12,650)),(lock,0,0,W,H),(kb,0,H-242,W,242)]:
  cancel(win)
  win.set_size_request(width,height)
  win.resize(width,height)
  win.move(x,y)
 cancel(surface)
 lift(0)
edge=None
class Edge:
 def __init__(self):
  x=self.x=C.CDLL('libX11.so.6')
  x.XOpenDisplay.restype=C.c_void_p
  p=self.p=C.c_void_p(x.XOpenDisplay(None))
  if not p:raise RuntimeError('No X display')
  # X11 InputOnly receives gestures without drawing over the Xfce panel.
  class Attributes(C.Structure):
   _fields_=[(s,C.c_ulong) for s in ('bg','pixel','border','bp')]+[(s,C.c_int) for s in ('bit','gravity','backing')]+[('planes',C.c_ulong),('backpixel',C.c_ulong),('save',C.c_int),('events',C.c_long),('dont',C.c_long),('override_redirect',C.c_int),('colormap',C.c_ulong),('cursor',C.c_ulong)]
  attrs=Attributes(override_redirect=1)
  self.win=x.XCreateWindow(p,x.XDefaultRootWindow(p),0,0,1,1,0,0,2,None,1<<9,C.byref(attrs))
  x.XSelectInput(p,self.win,4|8)
  self.resize()
  x.XMapRaised(p,self.win);x.XFlush(p)
  GLib.io_add_watch(x.XConnectionNumber(p),GLib.IO_IN,self.events)
 def resize(self):
  width=min(W//4,210)
  self.x.XMoveResizeWindow(self.p,self.win,(W-width)//2,0,width,15)
  self.x.XFlush(self.p)
 def raise_edge(self):
  self.x.XRaiseWindow(self.p,self.win);self.x.XFlush(self.p)
 def events(self,*_):
  ev=(C.c_long*24)()
  while self.x.XPending(self.p):
   self.x.XNextEvent(self.p,C.byref(ev))
   if ev[0]==5:open_shade()
  return True
shade=popup('GS • Уведомления')
shade.set_name('shade')
page=box(pad=14)
shade.add(page)
row=box(False)
add(page,row)
add(row,label('GSDeb 12 · '+Path('/etc/gsdeb/build').read_text().strip() if Path('/etc/gsdeb/build').is_file() else 'GSDeb 12','title'),True)
status=label('','small')
add(row,status)
def icon_btn(icon,tip,action):
 b=btn('',action)
 b.set_image(Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.LARGE_TOOLBAR))
 b.set_always_show_image(True);b.set_size_request(44,42)
 b.set_tooltip_text(tip)
 return b
silent=home/'.config/gs-silent'
def sound_mode():
 if silent.exists():silent.unlink();chime('volume')
 else:silent.touch()
 for prop in ('EnableEventSounds','EnableInputFeedbackSounds'):
  subprocess.Popen(['xfconf-query','-c','xsettings','-p','/Net/'+prop,'-s','false' if silent.exists() else 'true'])
 update_mode()
def update_mode():
 mode.set_image(Gtk.Image.new_from_icon_name('audio-volume-muted-symbolic' if silent.exists() else 'audio-volume-high-symbolic',Gtk.IconSize.LARGE_TOOLBAR))
mode=icon_btn('audio-volume-high-symbolic','Системные звуки',sound_mode)
add(row,mode)
update_mode()
add(row,icon_btn('preferences-system-symbolic','Настройки',lambda:launch('xfce4-settings-manager')))
add(row,icon_btn('window-close-symbolic','Закрыть',close_shade))
grid=Gtk.Grid(column_homogeneous=True,row_homogeneous=True,column_spacing=7,row_spacing=7)
add(page,grid)
actions=[
 ('Wi-Fi','network-wireless','gs-welcome --wifi'),
 ('Поворот','object-rotate-right','gs-rotation'),
 ('RU / EN','input-keyboard',lambda:keyboard(True)),
 ('Блокировка','system-lock-screen',lambda:lock_now()),
 ('Bluetooth','bluetooth','gs-bt --gui'),
 ('Приложения','system-software-install','xfce4-appfinder'),
 ('Карта SD','drive-removable-media','thunar /media/SD'),
 ('Питание','system-shutdown','gs-power')]
for i,(text,icon,action) in enumerate(actions):
 b=btn(text,(lambda cmd=action:launch(cmd)) if isinstance(action,str) else action)
 b.set_name('quick')
 image=Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.LARGE_TOOLBAR)
 image.set_pixel_size(28)
 b.set_image(image)
 b.set_always_show_image(True)
 b.set_image_position(Gtk.PositionType.TOP)
 b.set_size_request(118,72)
 grid.attach(b,i%4,i//4,1,1)
import socket,json
def light_request(command):
 with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
  sock.settimeout(.4)
  sock.connect('/run/gs-host/gs-panel.sock')
  sock.sendall((command+chr(10)).encode())
  return json.loads(sock.makefile('rb').read(4096))['level']
row=box(False)
add(page,row)
add(row,Gtk.Image.new_from_icon_name('display-brightness-symbolic',Gtk.IconSize.LARGE_TOOLBAR))
add(row,label('Яркость','small'))
slider=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,18,245,1)
slider.set_draw_value(False)
slider.set_size_request(-1,46)
add(row,slider,True)
pending=0
def brightness_changed(widget):
 global pending
 if pending:GLib.source_remove(pending)
 def apply():
  global pending
  pending=0
  try:light_request('light '+str(int(widget.get_value())))
  except (OSError,ValueError,KeyError):status.set_text('Яркость недоступна')
  return False
 pending=GLib.timeout_add(180,apply)
changed=slider.connect('value-changed',brightness_changed)
levelrow=box(False)
add(page,levelrow)
add(levelrow,Gtk.Image.new_from_icon_name('audio-volume-high-symbolic',Gtk.IconSize.LARGE_TOOLBAR))
add(levelrow,label('Звук      ','small'))
sound=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,100,5)
sound.set_draw_value(False);sound.set_size_request(-1,42)
add(levelrow,sound,True)
volume_path=home/'.config/gs-volume'
def level_changed(widget):
 target=volume_path.with_suffix('.shell')
 target.write_text(str(round(widget.get_value())))
 target.replace(volume_path)
level_signal=sound.connect('value-changed',level_changed)
def sync_sound():
 try:v=int(volume_path.read_text())
 except (OSError,ValueError):v=45
 sound.handler_block(level_signal)
 sound.set_value(v)
 sound.handler_unblock(level_signal)
add(page,Gtk.Separator())
def panel_status():
 sync_sound()
 try:
  power=Path('/sys/class/power_supply/battery/capacity').read_text().strip()
  status.set_text(time.strftime('%H:%M')+'    '+power+'%')
 except OSError:pass
 slider.handler_block(changed)
 try:
  slider.set_value(light_request('status'))
  slider.set_sensitive(True)
 except (OSError,KeyError,ValueError):slider.set_sensitive(False)
 finally:slider.handler_unblock(changed)
row=box(False)
add(page,row)
heading=label('Уведомления','title')
add(row,heading,True)
clean=btn(' Очистить ',lambda:clear())
add(row,clean)
sc=Gtk.ScrolledWindow()
sc.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
items=box()
sc.add(items)
add(page,sc,True)
notes=[]
def refresh():
 if getattr(refresh,'last',None)==notes:return
 refresh.last=notes.copy()
 heading.set_text('Уведомления'+('  ·  '+str(len(notes)) if notes else ''))
 clean.set_sensitive(bool(notes))
 for w in items.get_children():w.destroy()
 if not notes:add(items,label('Новых уведомлений нет','small',.5),True)
 for app,summary,body in notes:
  if app.endswith('   GSDeb 12') and summary=='Доступно новое обновление':
   button=btn('',lambda:launch('/usr/local/bin/gsdeb-ota --gui'),True)
   button.remove(button.get_child())
   card=box(gap=4,pad=4)
   add(card,label('GSDeb 12   ·   '+summary+'   ›'))
   info=label(body[:180],'small')
   info.set_line_wrap(True);info.set_max_width_chars(40)
   add(card,info)
   button.add(card);add(items,button)
   continue
  add(items,label(app[:50],'small'))
  for text in [summary,body]:
   if text:
    l=label(text[:512])
    l.set_line_wrap(True)
    l.set_line_wrap_mode(2)
    l.set_max_width_chars(48)
    add(items,l)
  add(items,Gtk.Separator())
 items.show_all()
def clear():
 notes.clear()
 refresh()
def notify(app,summary,body):
 chime('message')
 notes.insert(0,(time.strftime('%H:%M   ')+app,summary,body))
 del notes[30:]
 if shade.get_visible():refresh()
 return False
def monitor():
 global bus
 bus=Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SESSION_BUS_ADDRESS'],Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
 def receive(c,msg,incoming,*_):
  if incoming and msg.get_interface()=='org.freedesktop.Notifications' and msg.get_member()=='Notify':
   app,_,_,summary,body,*_=msg.get_body().unpack()
   GLib.idle_add(notify,app,summary,body)
   return None
  return msg
 bus.add_filter(receive,None)
 rule="type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
 bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus.Monitoring','BecomeMonitor',GLib.Variant('(asu)',([rule],0)),None,0,2000,None)
def open_shade(*_):
 if lock.get_visible() or dark.exists():return
 if shade.get_visible() and shade not in animations:
  shade.get_window().raise_()
  return
 kb.hide()
 sync_sound()
 refresh()
 x=(W-min(W,600))//2
 shade.move(x,0)
 shade.show_all()
 shade.get_window().raise_()
 animate(shade,-min(H//4,140),0,.16,lambda y:shade.get_window().move(x,y),panel_status)
lock=popup('GS • Блокировка')
lock.set_name('keyguard')
surface=Gtk.EventBox()
surface.set_visible_window(False)
overlay=Gtk.Overlay()
lock.add(overlay)
overlay.add(surface)
stage=Gtk.Fixed()
surface.add(stage)
center=box(gap=16)
card=Gtk.EventBox()
card.set_name('lockcard')
card.add(center)
stage.put(card,0,0)
add(center,Gtk.Image.new_from_icon_name('system-lock-screen-symbolic',Gtk.IconSize.DIALOG))
clock=label('','big',.5)
date=label('','title',.5)
add(center,clock)
add(center,date)
battery=label('','small',.5)
add(center,battery)
hint=label('↑   Проведите вверх для разблокировки','lockhint',.5)
add(center,hint)
pad=Gtk.Grid(column_spacing=6,row_spacing=5)
pad.set_halign(Gtk.Align.CENTER)
add(center,pad)
digits=''
blocked=0
distance=0
start=None
settle=0
def lift(value):
 global distance
 distance=max(0,min(H,value))
 if not distance or not hasattr(lift,'origin'):
  height=center.get_preferred_height()[1]
  width=center.get_preferred_width()[1]
  lift.origin=max(0,(W-width)//2),max(0,(H-height)//2)
  stage.move(card,*lift.origin)
 if card.get_realized():
  x,y=lift.origin
  offset=min(148,round(distance*.68))
  if getattr(lift,'pos',None)!=(x,y-offset):
   lift.pos=x,y-offset;card.get_window().move(*lift.pos)
def finish_unlock():
 if dark.exists():lock_now();return
 if Path('/run/gs-pin-enabled').exists():
  lock.move(0,0)
  unlock()
  lift(0)
 else:
  lock.hide()
  if edge:edge.raise_edge()
  GLib.timeout_add(100,chime,'unlock')
  lift(0)
def release_drag():
 if distance>=min(124,H*.16):
  animate(surface,min(distance,218),218,.12,lift,finish_unlock)
 else:animate(surface,distance,0,.11,lift)
 return False
def unlock():
 global digits
 if not Path('/run/gs-pin-enabled').exists():
  lock.hide();return
 if pad.get_visible():return
 surface.set_above_child(False)
 digits=''
 hint.set_text('Введите PIN')
 clock.hide();date.hide();pad.show_all()
def press_digit(k):
 global digits,blocked
 if time.monotonic()<blocked:return
 if k=='OK':
  if len(digits)<6:return
  ok=subprocess.run(['/usr/local/bin/sudo','-n','/usr/local/sbin/gs-config','verify'],input=digits.encode()).returncode==0
  digits=''
  if ok:pad.hide();lock.hide();chime('unlock')
  else:chime('error');blocked=time.monotonic()+3;hint.set_text('Неверный PIN. Повторите через 3 с.')
  return
 digits=digits[:-1] if k=='⌫' else (digits+k)[:12]
 hint.set_text('● '*len(digits) or 'Введите PIN')
for n,k in enumerate(list('123456789⌫0')+['OK']):
 b=btn(k,lambda k=k:press_digit(k));b.set_size_request(88,56)
 pad.attach(b,n%3,n//3,1,1)
def lock_now():
 global start,settle
 if (not lock.get_visible() or switcher and switcher.current) and getattr(lock_now,'ready',False):chime('lock')
 if switcher:switcher.reset()
 cancel(kb);cancel(shade)
 cancel(surface);cancel(stage);start=None
 lock.move(0,0)
 if settle:GLib.source_remove(settle);settle=0
 shade.hide()
 kb.hide()
 tick_clock()
 surface.set_above_child(True)
 lock.show_all()
 pad.hide()
 hint.set_text('↑   Проведите вверх для разблокировки')
 lift(0)
 lock.get_window().move(0,0)
 lock.get_window().raise_()
def down(w,e):
 global start
 if pad.get_visible() or surface in animations or settle:return
 start=e.y_root
def motion(w,e):
 if start is not None:lift(int(start-e.y_root))
def up(w,e):
 global start
 if start is None:return
 motion(w,e);start=None
 release_drag()
surface.connect('button-press-event',down)
surface.connect('motion-notify-event',motion)
surface.connect('button-release-event',up)
def tick_clock():
 d=datetime.datetime.now()
 if getattr(tick_clock,'last',None)==d.replace(second=0,microsecond=0):return
 tick_clock.last=d.replace(second=0,microsecond=0)
 clock.set_text(d.strftime('%H:%M'))
 date.set_text(['Пн','Вт','Ср','Чт','Пт','Сб','Вс'][d.weekday()]+d.strftime('  •  %d.%m.%Y'))
dark=Path('/run/gs-host/gs-dark')
def chime(name):
 if __name__!='__main__' or member:return
 import socket
 try:
  with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sock:
   sock.setblocking(False)
   sock.sendto(name.encode(),str(runtime/'effects.sock'))
 except OSError:pass



def power_status():
 try:
  path=Path('/sys/class/power_supply/battery')
  level=int((path/'capacity').read_text())
  plugged=(path/'status').read_text().strip() in ('Charging','Full')
  if getattr(power_status,'plug',plugged)!=plugged:chime('plug' if plugged else 'unplug')
  power_status.plug=plugged
  if not plugged and getattr(power_status,'prev',level)>15>=level:chime('low')
  power_status.prev=level
  value=str(level)+'%'
  battery.set_text(value+('   ·   Зарядка' if plugged and level<100 else ''))
  if getattr(power_status,'value',None)!=value:
   prop='/plugins/plugin-8/digital-time-format'
   result=subprocess.run(['xfconf-query','-c','xfce4-panel','-p',prop,'-n','-t','string','-s','%H:%M  '+value+'%'],timeout=3)
   if not result.returncode:power_status.value=value
 except (OSError,ValueError,subprocess.TimeoutExpired):pass
 try:
  online=Path('/sys/class/net/wlan0/operstate').read_text().strip()=='up'
  if getattr(power_status,'online',online)!=online:chime('online' if online else 'offline')
  power_status.online=online
 except OSError:pass
 return True
def stamp(name):
 try:return (Path('/run')/name).stat().st_mtime_ns
 except OSError:return 0
menu_stamp=stamp('gs-menu-request')
menu_child=None
relock=False
def tick():
 global menu_stamp,menu_child,relock
 volume_stamp=volume_path.stat().st_mtime_ns if volume_path.exists() else 0
 if getattr(tick,'volume',volume_stamp)!=volume_stamp:
  if getattr(tick,'feedback',0):GLib.source_remove(tick.feedback)
  def feedback():
   tick.feedback=0
   chime('volume')
   return False
  tick.feedback=GLib.timeout_add(260,feedback)
 tick.volume=volume_stamp
 if shade.get_visible():sync_sound()
 current=stamp('gs-menu-request')
 if current and current!=menu_stamp:
  menu_stamp=current
  if menu_child is None:
   relock=lock.get_visible()
   if switcher:switcher.reset()
   lock.hide();kb.hide();shade.hide()
   menu_child=subprocess.Popen(['/usr/local/bin/gs-power'])
 if menu_child and (menu_child.poll() is not None or dark.exists()):
  if menu_child.poll() is None:menu_child.terminate()
  menu_child=None
  if relock:lock_now()
 if dark.exists() and (not lock.get_visible() or surface in animations or switcher and (switcher.current or switcher.window.get_visible())):lock_now()
 if lock.get_visible():
  tick_clock()
  if switcher and switcher.current:switcher.current['host'].get_window().raise_()
  elif switcher and switcher.window.get_visible():
   if switcher.selected and kb.get_visible():kb.get_window().raise_()
  elif not dark.exists() and surface not in animations:lock.get_window().raise_()
 elif shade.get_visible():
  shade.get_window().raise_()
 elif not menu_child and edge:edge.raise_edge()
 return True
def scroll(w,e):
 global settle,goal
 if pad.get_visible() or surface in animations or start is not None:return True
 if settle:GLib.source_remove(settle)
 else:goal=distance
 goal=max(0,min(H,goal+(36 if e.direction==Gdk.ScrollDirection.DOWN else -36)))
 if goal>=min(124,H*.16):
  settle=0
  cancel(stage)
  animate(surface,min(distance,218),218,.125,lift,finish_unlock)
  return True
 animate(stage,distance,goal,.055,lift)
 def end_scroll():
  global settle
  settle=0
  cancel(stage);lift(goal)
  return release_drag()
 settle=GLib.timeout_add(95,end_scroll)
 return True
surface.add_events(Gdk.EventMask.POINTER_MOTION_MASK|Gdk.EventMask.SCROLL_MASK|Gdk.EventMask.BUTTON_PRESS_MASK|Gdk.EventMask.BUTTON_RELEASE_MASK)
surface.connect('scroll-event',scroll)
kb=popup('GS • RU EN')
kb.set_name('keyboard')
kb_marker=runtime/'gs-keyboard-open'
kb_marker.unlink(missing_ok=True)
kb.connect('show',lambda *_:kb_marker.touch())
kb.connect('hide',lambda *_:kb_marker.unlink(missing_ok=True))
keys=box(gap=3,pad=4)
keys.set_homogeneous(True)
kb.add(keys)
ru=True
shift=False
numbers=False
def keyboard(show):
 if switcher and switcher.selected:return
 if show and not lock.get_visible():
  shade.hide()
  if getattr(dismiss,'closing',False):
   cancel(kb);dismiss.closing=False;kb.move(0,H-242)
  fresh=not kb.get_visible()
  kb.show_all()
  if fresh:animate(kb,H,H-242,.15,lambda y:kb.get_window().move(0,y))
  kb.get_window().raise_()
 else:kb.hide()
def dismiss():
 if switcher and switcher.selected:switcher.back();return
 keyboard.closed=time.monotonic()
 dismiss.closing=True
 def done():
  dismiss.closing=False
  kb.hide()
 animate(kb,kb.get_position()[1],H,.14,lambda y:kb.get_window().move(0,y),done)
def switch(which):
 global ru,shift,numbers
 if which=='lang':ru=not ru;numbers=False
 if which=='shift':shift=not shift
 if which=='123':numbers=not numbers
 layout()
def layout():
 for b in keys.get_children():b.destroy()
 rows=['йцукенгшщзхъ','фывапролджэ','ячсмитьбюё'] if ru else ['qwertyuiop','asdfghjkl','zxcvbnm']
 if numbers:rows=['1234567890','@#%&*-+=()','!?/:;_"[]'] if not shift else ['~$^|<>','{}'+chr(92)+chr(39),chr(96)]
 for i,letters in enumerate(rows):
  row=box(False,3)
  row.set_homogeneous(True)
  add(keys,row,True)
  if i==2:add(row,btn('⇧',lambda:switch('shift'),shift),True)
  for ch in letters.upper() if shift else letters:
   add(row,btn(ch,lambda c=ch:send(c)),True)
  if i==2:add(row,btn('⌫',lambda:send('BackSpace')),True)
 row=box(False,3)
 add(keys,row,True)
 for text,act in [(' EN ' if ru else ' RU ',lambda:switch('lang')),(' ABC ' if numbers else ' 123 ',lambda:switch('123')),(' , ',lambda:send(',')),('Пробел' if ru else 'Space',lambda:send(' ')),(' . ',lambda:send('.')),('  ↵  ',lambda:send('Return')),('  ⌄  ',dismiss)]:
  add(row,btn(text,act,text.strip() in ('EN','RU')),True)
 keys.show_all()
class Typing:
 def __init__(self):
  self.x=C.CDLL('libX11.so.6')
  self.xt=C.CDLL('libXtst.so.6')
  self.x.XOpenDisplay.restype=C.c_void_p
  self.ptr=C.c_void_p(self.x.XOpenDisplay(None))
  if not self.ptr:raise RuntimeError('No display')
  self.x.XKeysymToKeycode.restype=C.c_ubyte
  self.x.XkbKeycodeToKeysym.restype=C.c_ulong
  self.codes=[]
  for k in range(248,7,-1):
   if not any(self.x.XkbKeycodeToKeysym(self.ptr,k,g,l) for g in (0,1) for l in (0,1)):self.codes.append(k)
  self.codes=self.codes[:4]
  self.index=0
  self.serial={}
 def release(self,k,serial):
  if self.serial[k]==serial:
   self.x.XChangeKeyboardMapping(self.ptr,k,2,(C.c_ulong*2)(0,0),1)
   self.x.XFlush(self.ptr)
  return False
 def type(self,ch):
  ptr,lib,xt=self.ptr,self.x,self.xt
  sym=Gdk.unicode_to_keyval(ord(ch)) if len(ch)==1 else Gdk.keyval_from_name(ch)
  key=lib.XKeysymToKeycode(ptr,C.c_ulong(sym))
  use_shift=False
  if key:
   normal=lib.XkbKeycodeToKeysym(ptr,key,0,0)
   upper=lib.XkbKeycodeToKeysym(ptr,key,0,1)
   if normal!=sym:
    if upper==sym:use_shift=True
    else:key=0
  if not key or key in self.codes:
   if not self.codes:raise RuntimeError('No spare keycode')
   key=self.codes[self.index%len(self.codes)]
   self.index+=1
   self.serial[key]=self.index
   lower=Gdk.keyval_to_lower(sym)
   upper=Gdk.keyval_to_upper(sym)
   use_shift=lower!=sym
   lib.XChangeKeyboardMapping(ptr,key,2,(C.c_ulong*2)(lower,upper),1)
   lib.XSync(ptr,0)
   GLib.timeout_add(450,self.release,key,self.index)
  if use_shift:xt.XTestFakeKeyEvent(ptr,50,1,0)
  xt.XTestFakeKeyEvent(ptr,key,1,0)
  xt.XTestFakeKeyEvent(ptr,key,0,0)
  if use_shift:xt.XTestFakeKeyEvent(ptr,50,0,0)
  lib.XFlush(ptr)
typing=None
def send(ch):
 global shift,typing
 chime('key')
 if switcher and switcher.selected:switcher.key(ch)
 else:
  if typing is None:typing=Typing()
  typing.type(ch)

 if shift and len(ch)==1:shift=False;layout()
def access():
 global listener
 gi.require_version('Atspi','2.0')
 from gi.repository import Atspi
 Atspi.init()
 Atspi.set_timeout(400,1200)
 active=[None]
 def editable(src):
  state=src.get_state_set()
  return state.contains(Atspi.StateType.EDITABLE) or src.get_role() in (Atspi.Role.TERMINAL,Atspi.Role.PASSWORD_TEXT,Atspi.Role.ENTRY)
 def caret(event,*_):
  try:
   if not kb.get_visible() and editable(event.source) and event.source.get_state_set().contains(Atspi.StateType.FOCUSED):
    active[0]=event.source;keyboard(True)
  except GLib.Error:pass
 def focus(event,*_):
  if not event.detail1:
   if active[0]==event.source:active[0]=None
   return
  src=event.source
  try:
   state=src.get_state_set()
   role=src.get_role_name()
   show=editable(src)
   active[0]=src if show else None
   if role not in ('frame','window','panel','application','filler'):keyboard(show)
  except GLib.Error:pass
 listener=Atspi.EventListener.new(focus,None)
 listener.register('object:state-changed:focused')
 access.caret=Atspi.EventListener.new(caret,None)
 access.caret.register('object:text-caret-moved')
 last=[stamp('gs-tap')]
 class Cursor(C.Structure):
  _fields_=[('x',C.c_short),('y',C.c_short),('width',C.c_ushort),('height',C.c_ushort),('hx',C.c_ushort),('hy',C.c_ushort),('serial',C.c_ulong),('pixels',C.c_void_p),('atom',C.c_ulong),('name',C.c_char_p)]
 lib=C.CDLL('libX11.so.6')
 lib.XOpenDisplay.restype=C.c_void_p
 display=C.c_void_p(lib.XOpenDisplay(None))
 fixes=C.CDLL('libXfixes.so.3')
 fixes.XFixesGetCursorImage.restype=C.POINTER(Cursor)
 def tapped():
  value=stamp('gs-tap')
  if value!=last[0]:
   last[0]=value
   if not kb.get_visible() and not dark.exists():chime('tap')
   if not kb.get_visible() and not lock.get_visible() and not dark.exists() and not shade.get_visible():
    GLib.timeout_add(130,recheck)
  return True
 def recheck():
  if time.monotonic()-getattr(keyboard,'closed',0)<.45 or lock.get_visible() or kb.get_visible():return False
  if display:
   image=fixes.XFixesGetCursorImage(display)
   if image:
    name=image.contents.name
    lib.XFree(image)
    if name in (b'xterm',b'text',b'vertical-text',b'ibeam'):
     keyboard(True)
     return False
  if active[0] is not None:
   try:
    if active[0].get_state_set().contains(Atspi.StateType.FOCUSED):keyboard(True)
   except GLib.Error:active[0]=None
  return False
 GLib.timeout_add(90,tapped)
 print('accessibility ready')
def main():
 global edge,switcher
 position()
 screen.connect('size-changed',position)
 layout()
 if member:
  try:access()
  except Exception as e:print(e)
  x=C.CDLL('libX11.so.6');x.XOpenDisplay.restype=C.c_void_p
  d=C.c_void_p(x.XOpenDisplay(None));root=x.XDefaultRootWindow(d)
  atom=x.XInternAtom(d,b'_GS_KEYS',0)
  x.XSelectInput(d,root,1<<22);x.XFlush(d)
  def events(*_):
   ev=(C.c_long*24)()
   while x.XPending(d):
    x.XNextEvent(d,ev)
    if ev[0]==28 and ev[5]==atom:keyboard(not kb.get_visible())
   return True
  GLib.io_add_watch(x.XConnectionNumber(d),GLib.IO_IN,events)
  Gtk.main();return
 import runpy
 switcher=runpy.run_path('/usr/local/bin/gs-login.py')['Switcher'](globals())
 edge=Edge()
 power_status()
 GLib.timeout_add_seconds(12,power_status)
 GLib.timeout_add(350,tick)
 def activate_access():
  if os.environ.get('DISPLAY','').split('.')[0]==':8' and not (runtime/'at-spi/bus_8').is_socket():return True
  try:access()
  except Exception as e:print('access',repr(e))
  return False
 if activate_access():GLib.timeout_add_seconds(4,activate_access)
 for fn in (monitor,):
  try:fn()
  except Exception as e:print(fn.__name__,repr(e))
 if '--lock' in sys.argv:lock_now()
 lock_now.ready=True
 import signal
 (runtime/'gs-shell.pid').write_text(str(os.getpid()))
 GLib.unix_signal_add(0,signal.SIGUSR1,lambda:(open_shade(),True)[1])
 GLib.unix_signal_add(0,signal.SIGUSR2,lambda:(keyboard(True),True)[1])
 print('GS shell ready')
 Gtk.main()
if __name__=='__main__':main()
