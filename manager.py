import json, os, sys, subprocess, time, threading, queue
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import mido
import copy, re, shutil, datetime
import cq5
from editor14 import EditorMixin
from live20 import LiveMixin
from extras20 import ExtraMixin
from update20 import UpdateMixin, VERSION
from mixers21 import MixerMixin, capture_matches
from ui21 import tip
mido.set_backend('mido.backends.rtmidi')
ROOT=Path(os.getenv('LOCALAPPDATA', str(Path.home())))/'APC Lighting Manager'
CONFIG=ROOT/'config.json'
COLORS='000000 1E1E1E 7F7F7F FFFFFF FF4C4C FF0000 590000 190000 FFBD6C FF5400 591D00 271B00 FFFF4C FFFF00 595900 191900 88FF4C 54FF00 1D5900 142B00 4CFF4C 00FF00 005900 001900 4CFF5E 00FF19 00590D 001902 4CFF88 00FF55 00591D 001F12 4CFFB7 00FF99 005935 001912 4CC3FF 00A9FF 004152 001019 4C88FF 0055FF 001D59 000819 4C4CFF 0000FF 000059 000019 874CFF 5400FF 190064 0F0030 FF4CFF FF00FF 590059 190019 FF4C87 FF0054 59001D 220013 FF1500 993500 795100 436400 033900 005735 00547F 0000FF 00454F 2500CC 7F7F7F 202020 FF0000 BDFF2D AFED06 64FF09 108B00 00FF87 00A9FF 002AFF 3F00FF 7A00FF B21A7D 402100 FF4A00 88E106 72FF15 00FF00 3BFF26 59FF71 38FFCC 5B8AFF 3151C6 877FE9 D31DFF FF005D FF7F00 B9B000 90FF00 835D07 392b00 144C10 0D5038 15152A 16205A 693C1C A8000A DE513D D86A1C FFE126 9EE12F 67B50F 1E1E30 DCFF6B 80FFBD 9A99FF 8E66FF 404040 757575 E0FFFF A00000 350000 1AD000 074200 B9B000 3F3100 B35F00 4B1502'.split()
LEVELS=[10,25,50,65,75,90,100]
assert len(COLORS)==128

def note_at(row,col): return (7-row)*8+col

def msg(note,pad): return mido.Message('note_on',channel=pad['level'],note=note,velocity=pad['color'])

def defaults():
    p=[dict(color=0,level=0,label='',active_level=6,managed=False) for _ in range(64)]
    p[59]=dict(color=3,level=0,label='Шар белый',active_level=6,managed=True)
    return dict(profiles={},macros={},theme='light',banks={},admin_pin=None,extra_inputs=[],github_repo='ToxaSM/APC-Lighting-Manager',auto_updates=True,pads=p, hardware_out='',hardware_in='',virtual_in='APC_TO_PRODMX',virtual_out='PRODMX_TO_APC',exe='',project='',mode='direct',watch=False,process='Pro2.exe')

def load(path=CONFIG):
    d=defaults()
    if Path(path).exists():
        x=json.loads(Path(path).read_text(encoding='utf-8')); d.update(x)
    if len(d['pads'])!=64: raise ValueError('Нужно 64 кнопки')
    for p in d['pads']:
        if not (type(p['color']) is int and 0<=p['color']<128 and type(p['level']) is int and 0<=p['level']<7): raise ValueError('Некорректная конфигурация кнопки')
    for p in d['pads']:
        p.setdefault('active_level',6); p.setdefault('managed',p['color']!=0)
        if type(p['active_level']) is not int or not 0<=p['active_level']<7: raise ValueError('Некорректная активная яркость')
    return d

def save(d):
    ROOT.mkdir(parents=True,exist_ok=True); t=CONFIG.with_suffix('.tmp'); t.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8'); t.replace(CONFIG)

def pick(names, saved, hardware=False):
    if saved in names: return saved
    base=lambda n: re.sub(r' \d+$','',n).casefold()
    hits=[n for n in names if saved and base(n)==base(saved)]
    if len(hits)==1:return hits[0]
    if hardware:
        hits=[n for n in names if 'apc mini mk2' in n.lower() and 'midiin2' not in n.lower() and 'midiout2' not in n.lower()]
        if len(hits)==1: return hits[0]
    raise RuntimeError('Порт не найден: '+(saved or 'APC mini mk2')+'; доступно: '+', '.join(names))

def initialize(out,pads):
    for n,p in enumerate(pads):
        out.send(msg(n,p))

def direct(d):
    with mido.open_output(pick(mido.get_output_names(),d['hardware_out'],True)) as out:
        initialize(out,d['pads']); time.sleep(.15)

def launch(d):
    exe=Path(d['exe'])
    if not exe.is_file(): raise RuntimeError('Выберите EXE программы PRO DMX')
    args=[str(exe)]
    if d['project']:
        if not Path(d['project']).is_file(): raise RuntimeError('Файл проекта не найден')
        args.append(d['project'])
    subprocess.Popen(args,cwd=str(exe.parent))

def translate(m,pads,active):
    # PRO DMX Output convention: channel 7 = ON, channel 1 = OFF.
    if m.type not in ('note_on','note_off') or not 0<=m.note<64:
        return m
    n=m.note; p=pads[n]
    if m.type=='note_off' or m.velocity==0: active[n]=False
    elif m.channel==6: active[n]=True
    elif m.channel==0: active[n]=False
    else: return m
    if not p['managed']: return m
    return render(n,p,active[n])

def render(n,p,on):
    return msg(n,dict(color=p['color'],level=p['active_level'] if on else p['level']))

class Bridge:
    def __init__(self,d,events,dark=False):
        self.d=copy.deepcopy(d); self.events=events; self.stop=threading.Event(); self.ready=threading.Event(); self.error=None; self.commands=queue.Queue(); self.thread=threading.Thread(target=self.run,daemon=True); self.active=[False]*64; self.dark=dark
        self.learn_lock=threading.Lock();self.learn_kind=None;self.learn_deadline=0;self.learn_seen=False;self.learn_note=None
    def arm_learn(self,kind):
        with self.learn_lock:
            self.learn_kind=kind;self.learn_seen=False;self.learn_deadline=time.monotonic()+15
    def cancel_learn(self):
        with self.learn_lock:self.learn_kind=None
    def capture_learn(self,m):
        with self.learn_lock:
            if self.learn_note is not None and m.type in ('note_off','note_on') and m.note==self.learn_note and (m.type=='note_off' or m.velocity==0):
                self.learn_note=None;return True
            now=time.monotonic()
            if now>self.learn_deadline:self.learn_kind=None
            if not capture_matches(self.learn_kind,m):return False
            if not self.learn_seen:
                self.events.put(('learn21',m));self.learn_seen=True
            if self.learn_kind=='pad':
                self.learn_note=m.note;self.learn_kind=None
            else:self.learn_deadline=now+.65
            return True
    def run(self):
        from contextlib import ExitStack
        d=self.d; pads=d['pads']; last=[None]*64
        try:
            with ExitStack() as virtual:
                vi=pick(mido.get_output_names(),d['virtual_in']); vo=pick(mido.get_input_names(),d['virtual_out'])
                if re.sub(r' \d+$','',vi).casefold()==re.sub(r' \d+$','',vo).casefold() or 'apc mini mk2' in vi.lower() or 'apc mini mk2' in vo.lower(): raise RuntimeError('Нужны два разных виртуальных порта loopMIDI')
                proout=virtual.enter_context(mido.open_output(vi)); proinput=virtual.enter_context(mido.open_input(vo))
                hardware=None; hwinput=hwout=None; retry=0; check=0; extras={}; extra_check=0
                try:
                    while not self.stop.is_set():
                        now=time.monotonic()
                        if now>=extra_check:
                            extra_check=now+2
                            available=mido.get_input_names()
                            for name,port in list(extras.items()):
                                if name not in available:
                                    port.close();extras.pop(name)
                            for stored in d.get('extra_inputs',[]):
                                try:
                                    name=pick(available,stored)
                                    if name in extras or name in (vo,d['hardware_in']) or re.sub(r' \d+$','',name).casefold() in {re.sub(r' \d+$','',x).casefold() for x in (vi,vo)}:continue
                                    extras[name]=mido.open_input(name)
                                except Exception:pass
                        for name,port in list(extras.items()):
                            try:
                                for m in port.iter_pending():
                                    if not self.dark:proout.send(m)
                            except Exception:
                                port.close();extras.pop(name,None)
                        if hardware is None and now>=retry:
                            stack=ExitStack()
                            try:
                                hi=pick(mido.get_input_names(),d['hardware_in'],True); ho=pick(mido.get_output_names(),d['hardware_out'],True)
                                if hi==vo or ho==vi: raise RuntimeError('Физический порт совпадает с виртуальным')
                                hwout=stack.enter_context(mido.open_output(ho)); hwinput=stack.enter_context(mido.open_input(hi))
                                for n,p in enumerate(pads): hwout.send(msg(n,dict(color=0,level=0)) if self.dark else (render(n,p,self.active[n]) if p['managed'] else (last[n] or msg(n,p))))
                                hardware=stack; check=now+1; self.ready.set(); self.events.put('MIDI-мост подключён; подсветка восстановлена')
                            except Exception as e:
                                stack.close(); retry=now+2; self.events.put('Ожидание APC: '+str(e))
                        try:
                            for m in proinput.iter_pending():
                                self.events.put(('midi',str(m)))
                                out=translate(m,pads,self.active)
                                if m.type in ('note_on','note_off') and 0<=m.note<64: last[m.note]=m
                                if hardware and not self.dark: hwout.send(out)
                            while True:
                                try: cmd=self.commands.get_nowait()
                                except queue.Empty: break
                                if cmd[0]=='dark':
                                    self.dark=cmd[1]
                                    if self.dark:self.active=[False]*64; last=[None]*64
                                    if hardware:
                                        for n,p in enumerate(pads):hwout.send(msg(n,dict(color=0,level=0)) if self.dark else (render(n,p,self.active[n]) if p['managed'] else (last[n] or msg(n,p))))
                                elif cmd[0]=='send':
                                    if not self.dark:proout.send(cmd[1])
                                elif cmd[0]=='config':
                                    pads=cmd[1]
                                    if hardware and not self.dark:
                                        for n,p in enumerate(pads):
                                            hwout.send(render(n,p,self.active[n]) if p['managed'] else msg(n,p))
                                else:
                                    n,p=cmd; pads[n]=p
                                    if hardware and not self.dark: hwout.send(render(n,p,self.active[n]))
                            if hardware:
                                if now>=check:
                                    if hi not in mido.get_input_names() or ho not in mido.get_output_names(): raise OSError('APC отключён')
                                    check=now+1
                                for m in hwinput.iter_pending():
                                    if self.capture_learn(m):continue
                                    self.events.put(('hardware',m))
                                    if not self.dark:proout.send(m)
                        except Exception as e:
                            if not hardware: raise
                            hardware.close(); hardware=None; retry=now+1; self.events.put('Переподключение APC: '+str(e))
                        self.stop.wait(.005)
                finally:
                    for port in extras.values():port.close()
                    if hardware:
                        try:
                            for n in range(64):hwout.send(msg(n,dict(color=0,level=0)))
                        except Exception:pass
                        hardware.close()
        except Exception as e:
            self.error=str(e); self.events.put('Ошибка моста: '+str(e))
        finally: self.ready.set()

class App(EditorMixin, LiveMixin, UpdateMixin, ExtraMixin, MixerMixin):
    def __init__(self,root):
        self.root=root; self.d=load(); self.sel=59; self.bridge=None; self.events=queue.Queue(); self.buttons={}; self.vars={}; self.tray=None; self.launch_pending=False; self.watching=False; self.last_running=None; self.loglines=[]; self.watch_result=queue.Queue(); self.watch_busy=False
        root.title('APC mini MK2 Lighting Manager '+VERSION); root.geometry('1100x820'); root.minsize(1050,780)
        self.icon_path=Path(__file__).resolve().with_name('apc.ico')
        if self.icon_path.exists():
            try: root.iconbitmap(str(self.icon_path))
            except tk.TclError: pass
        top=ttk.Frame(root,padding=12); top.pack(fill='both',expand=True)
        ttk.Label(top,text='APC mini MK2  /  Lighting Manager',font=('Segoe UI',20,'bold')).pack(anchor='w')
        toolbar=ttk.Frame(top);toolbar.pack(fill='x',pady=(8,10))
        for name,fn,helptext in [
            ('Открыть CQ5…',self.project_open14,'Открыть проект PRO DMX для редактирования'),
            ('Микшеры…',self.mixers21,'Выбрать фейдер и сцены, яркостью которых он управляет'),
            ('Монитор',self.live20,'Управление сценами и уровнями через MIDI-мост'),
            ('Запустить PRO DMX',self.start,'Запустить PRO DMX с выбранным режимом подключения')]:
            btn=ttk.Button(toolbar,text=name,command=lambda fn=fn:self.safe(fn));btn.pack(side='left',padx=(0,6));tip(btn,helptext)
        body=ttk.Frame(top); body.pack(fill='both',expand=True)
        grid=ttk.LabelFrame(body,text='Матрица APC — вид сверху',padding=8); grid.pack(side='left',anchor='n')
        # Fixed pixel cells: labels and window resizing cannot change pad geometry.
        for r in range(8):
            for c in range(8):
                n=note_at(r,c); cell=tk.Frame(grid,width=76,height=60); cell.grid(row=r,column=c,padx=2,pady=2); cell.pack_propagate(False)
                b=tk.Button(cell,command=lambda n=n:self.select(n),font=('Segoe UI',9),wraplength=68,padx=0,pady=0); b.pack(fill='both',expand=True); self.buttons[n]=b
        editor=ttk.LabelFrame(body,text='Настройки кнопки',padding=12); editor.pack(side='right',fill='y',padx=(10,0))
        self.title=ttk.Label(editor,font=('Segoe UI',12,'bold')); self.title.pack(anchor='w')
        self.levels14=LEVELS; self.setup14(editor)
        self.label=tk.StringVar(); ttk.Entry(editor,textvariable=self.label,width=35).pack(fill='x',pady=5)
        ttk.Label(editor,text='Цвет (Velocity 0–127)').pack(anchor='w')
        pal=ttk.Frame(editor); pal.pack(pady=5)
        self.swatches=[]
        for i,col in enumerate(COLORS):
            b=tk.Button(pal,bg='#'+col,activebackground='#'+col,width=2,height=1,command=lambda i=i:self.color(i)); b.grid(row=i//16,column=i%16,padx=0,pady=0); self.swatches.append(b)
        self.color_var=tk.IntVar(); self.level=tk.StringVar(); self.preview=ttk.Label(editor); self.preview.pack(anchor='w')
        ttk.Label(editor,text='Яркость неактивной кнопки').pack(anchor='w',pady=(8,0)); ttk.Combobox(editor,textvariable=self.level,values=[str(x)+'%' for x in LEVELS],state='readonly').pack(fill='x')
        self.active_level=tk.StringVar(); ttk.Label(editor,text='Яркость активной кнопки').pack(anchor='w'); ttk.Combobox(editor,textvariable=self.active_level,values=[str(x)+'%' for x in LEVELS],state='readonly').pack(fill='x')
        self.managed=tk.BooleanVar(); ttk.Checkbutton(editor,text='Фиксировать цвет в MIDI-мосте',variable=self.managed).pack(anchor='w')
        ttk.Button(editor,text='Записать в выбранную кнопку',command=self.commit).pack(fill='x',pady=5)
        ttk.Button(editor,text='Проверить выбранную кнопку',command=lambda:self.safe(self.test)).pack(fill='x')
        ttk.Label(editor,text='Проверка меняет только LED, не сцену.').pack(anchor='w')
        ttk.Separator(editor).pack(fill='x',pady=12)
        ttk.Button(editor,text='Удалить выбранную кнопку',command=lambda:self.safe(self.delete_pad)).pack(fill='x',pady=(0,5))
        ttk.Button(editor,text='Сбросить все 64 кнопки…',command=lambda:self.safe(self.reset_pads)).pack(fill='x')
        self.status=tk.StringVar(value='Готово'); ttk.Label(top,textvariable=self.status,wraplength=980).pack(anchor='w',pady=(8,0))
        # Persistent variables are independent of the settings window.
        for key in ('hardware_in','hardware_out','virtual_in','virtual_out','exe','project'):
            self.vars[key]=tk.StringVar(value=self.d[key])
        self.mode=tk.StringVar(value=self.d['mode']); self.settings_window=None
        menu=tk.Menu(root,tearoff=False); root.config(menu=menu)
        def section(name, entries):
            m=tk.Menu(menu,tearoff=False); menu.add_cascade(label=name,menu=m)
            for label,fn in entries:
                if label is None: m.add_separator()
                else: m.add_command(label=label,command=lambda fn=fn:self.safe(fn))
            return m
        file_menu=section('Файл',[('Сохранить настройки панели',self.store),('Импорт настроек JSON…',self.import_config),('Резервная копия JSON…',self.export_config),(None,None),('Открыть проект PRO DMX (CQ5)…',self.project_open14),('Сохранить проект PRO DMX (CQ5)…',self.save_project14),(None,None),('Выход',self.quit)])
        device_menu=section('Устройства',[('Подключение и запуск…',self.connection_settings),('Автозапуск и наблюдение…',self.automation),('Обновить список MIDI-портов',self.refresh),(None,None),('Отправить подсветку',self.apply),('Запустить только MIDI-мост',lambda:self.start(False)),('Остановить MIDI-мост',self.stop_bridge),('Свернуть в трей',self.hide)])
        pro_menu=section('PRO DMX',[('Микшеры и фейдеры…',self.mixers21),('Группы отключения сцен (Release List)…',self.groups14),('Импорт названий и цветов сцен',self.sync_pads14),(None,None),('Запустить PRO DMX',self.start),('Отменить действие (Ctrl+Z)',self.undo14),('Повторить действие (Ctrl+Y)',self.redo14),('Массовая настройка кнопок',self.mass14)])
        help_menu=section('Справка',[('О программе',lambda:messagebox.showinfo('О программе','APC mini MK2 Lighting Manager '+VERSION+'\nРедактор подсветки и MIDI-мост для PRO DMX 2.3.1.')),('Журнал MIDI',self.show_log),('Сохранить журнал…',self.save_log)])
        root.bind('<Control-s>',lambda e:self.safe(self.store))
        root.bind('<Control-o>',lambda e:self.safe(self.project_open14))
        self.palette20=COLORS; self.setup20(pro_menu); self.extras_setup(device_menu); self.setup_updates(help_menu); self.select(59);
        if self.d['project'] and Path(self.d['project']).is_file(): self.safe(lambda:self.load_project14(self.d['project']))
        self.safe(self.refresh); root.after(100,self.poll); root.protocol('WM_DELETE_WINDOW',self.close)
    def connection_settings(self):
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.lift(); return
        w=tk.Toplevel(self.root); self.settings_window=w; w.title('Настройки — подключение и запуск'); w.geometry('760x350'); w.minsize(650,320); w.transient(self.root)
        settings=ttk.Frame(w,padding=15); settings.pack(fill='both',expand=True)
        for row,(key,label) in enumerate([('hardware_in','Вход APC'),('hardware_out','Выход APC'),('virtual_in','Вход PRO DMX'),('virtual_out','Выход PRO DMX'),('exe','PRO DMX EXE'),('project','Проект (необязательно)')]):
            ttk.Label(settings,text=label).grid(row=row,column=0,sticky='w',pady=5)
            if row<4:
                field=ttk.Combobox(settings,textvariable=self.vars[key]); setattr(self,key+'_widget',field)
            else: field=ttk.Entry(settings,textvariable=self.vars[key])
            field.grid(row=row,column=1,sticky='ew',padx=8)
            if row>=4: ttk.Button(settings,text='Обзор…',command=lambda k=key:self.browse(k)).grid(row=row,column=2)
        settings.columnconfigure(1,weight=1)
        modes=ttk.Frame(settings); modes.grid(row=6,column=0,columnspan=3,sticky='w',pady=10)
        ttk.Radiobutton(modes,text='Прямой запуск',variable=self.mode,value='direct').pack(side='left')
        ttk.Radiobutton(modes,text='MIDI-мост',variable=self.mode,value='bridge').pack(side='left',padx=12)
        ttk.Label(settings,text='После смены портов перезапустите MIDI-мост.').grid(row=7,column=0,columnspan=3,sticky='w')
        buttons=ttk.Frame(settings); buttons.grid(row=8,column=0,columnspan=3,sticky='ew',pady=12)
        ttk.Button(buttons,text='Обновить порты',command=lambda:self.safe(self.refresh)).pack(side='left')
        ttk.Button(buttons,text='Только мост',command=lambda:self.safe(lambda:self.start(False))).pack(side='left',padx=4)
        ttk.Button(buttons,text='Запустить PRO DMX',command=lambda:self.safe(self.start)).pack(side='left',padx=4)
        def done():
            self.store(); w.destroy()
        ttk.Button(buttons,text='Сохранить и закрыть',command=lambda:self.safe(done)).pack(side='right')
        self.refresh()
    def replace_pads(self,pads):
        self.d['pads']=pads; self.selection_loaded=False; self.select(self.sel); self.store()
    def delete_pad(self):
        if messagebox.askyesno('Удаление','Сбросить выделенные кнопки? MIDI-триггеры PRO DMX останутся.'):
            self.commit(); self.remember(); p=copy.deepcopy(self.d['pads']);
            for n in self.multi: p[n]=dict(color=0,level=0,label='',active_level=6,managed=False)
            self.replace_pads(p)
            if not (self.bridge and self.bridge.thread.is_alive()) and not self.watching:
                try:self.test()
                except Exception:pass
    def reset_pads(self):
        if messagebox.askyesno('Сброс','Очистить все 64 кнопки?'):
            self.remember(); self.replace_pads([dict(color=0,level=0,label='',active_level=6,managed=False) for _ in range(64)])
            if not (self.bridge and self.bridge.thread.is_alive()) and not self.watching:direct(self.d)
    def export_config(self):
        self.store(); p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('JSON','*.json')]);
        if p:Path(p).write_text(json.dumps(self.d,ensure_ascii=False,indent=2),encoding='utf-8')
    def import_config(self):
        p=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
        if not p:return
        d=load(p)
        if self.bridge and self.bridge.thread.is_alive():raise RuntimeError('Остановите мост перед импортом')
        self.store(); shutil.copy2(CONFIG,ROOT/('backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json'))
        if self.doc and self.doc['dirty'] and not messagebox.askyesno('CQ5','Отбросить несохранённый проект?'):return
        self.d=d; self.doc=None; self.undo_stack.clear();self.redo_stack.clear(); self.selection_loaded=False
        for k,v in self.vars.items():v.set(d[k])
        self.mode.set(d['mode']); self.replace_pads(d['pads'])
        if d['project'] and Path(d['project']).is_file():self.load_project14(d['project'])
        self.theme20(False)
    def show_log(self):
        w=tk.Toplevel(self.root); w.title('MIDI: PRO DMX → APC'); w.geometry('750x480'); self.logwidget=tk.Text(w); self.logwidget.pack(fill='both',expand=True); self.logwidget.insert('end','\n'.join(self.loglines)+'\n')
        ttk.Button(w,text='Сохранить журнал',command=lambda:self.safe(self.save_log)).pack()
    def save_log(self):
        p=filedialog.asksaveasfilename(defaultextension='.txt');
        if p:Path(p).write_text('\n'.join(self.loglines),encoding='utf-8')
    def automation(self):
        w=tk.Toplevel(self.root); w.title('Автоматизация'); w.geometry('520x230'); proc=tk.StringVar(value=self.d.get('process','Pro2.exe')); watch=tk.BooleanVar(value=self.d.get('watch',False))
        ttk.Label(w,text='Имя процесса PRO DMX (EXE)').pack(); ttk.Entry(w,textvariable=proc).pack(fill='x',padx=12)
        ttk.Checkbutton(w,text='Отслеживать запуск и закрытие PRO DMX',variable=watch).pack(anchor='w')
        import winreg
        key=r'Software\Microsoft\Windows\CurrentVersion\Run'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_READ) as k:
            try:winreg.QueryValueEx(k,'APC Lighting Manager'); enabled=True
            except FileNotFoundError:enabled=False
        auto=tk.BooleanVar(value=enabled); ttk.Checkbutton(w,text='Автозапуск Windows (в трей)',variable=auto).pack(anchor='w')
        def apply():
            if not re.fullmatch(r'[^\\/:*?"<>|]+\.exe',proc.get(),re.I):raise ValueError('Укажите имя EXE')
            self.d.update(watch=watch.get(),process=proc.get()); self.store()
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as k:
                if auto.get():
                    args=[sys.executable,'--watch'] if getattr(sys,'frozen',False) else [str(Path(sys.executable).with_name('pythonw.exe')),str(Path(__file__).resolve()),'--watch']
                    winreg.SetValueEx(k,'APC Lighting Manager',0,winreg.REG_SZ,subprocess.list2cmdline(args))
                else:
                    try:winreg.DeleteValue(k,'APC Lighting Manager')
                    except FileNotFoundError:pass
            self.stop_bridge()
            if watch.get():self.begin_watch()
            w.destroy()
        ttk.Button(w,text='Сохранить и применить',command=lambda:self.safe(apply)).pack(pady=12)
    def begin_watch(self):
        if self.watching:return
        if self.bridge and self.bridge.thread.is_alive():raise RuntimeError('Сначала остановите мост')
        self.watching=True; self.last_running=None; self.watch_busy=False; self.watch_tick()
    def watch_tick(self):
        if not self.watching:return
        if not self.bridge or not self.bridge.thread.is_alive():
            self.bridge=Bridge(self.d,self.events,dark=True); self.bridge.thread.start(); self.last_running=None
        if not self.watch_busy:
            self.watch_busy=True
            def worker():
                try:
                    import psutil
                    name=self.d.get('process','Pro2.exe').casefold(); result=any((p.info.get('name') or '').casefold()==name for p in psutil.process_iter(['name']))
                    self.watch_result.put(result)
                except Exception as e:self.events.put(str(e)); self.watch_result.put(None)
            threading.Thread(target=worker,daemon=True).start()
        try:
            running=self.watch_result.get_nowait(); self.watch_busy=False
            if running is not None and running!=self.last_running:
                self.bridge.commands.put(('dark',not running)); self.last_running=running;
                if not running:self.cancel_timers()
                self.status.set('PRO DMX работает' if running else 'Ожидание PRO DMX — LED выключены')
        except queue.Empty:pass
        self.watch_timer=self.root.after(1500,self.watch_tick)
    def project_editor(self):
        path=filedialog.askopenfilename(filetypes=[('PRO DMX CQ5','*.cq5')]);
        if not path:return
        raw,scenes=cq5.read(path); w=tk.Toplevel(self.root); w.title('Проект PRO DMX — '+Path(path).name); w.geometry('800x560')
        ttk.Label(w,text='Выберите сцены. Note 0–63. Изменения только в копии CQ5.').pack(anchor='w')
        table=ttk.Treeview(w,columns=('name','note','on','off'),show='headings',selectmode='extended')
        for k,label in [('name','Сцена'),('note','Note'),('on','Текущий ON'),('off','Текущий OFF')]:table.heading(k,text=label)
        table.column('note',width=65); table.pack(fill='both',expand=True)
        notes={str(s['index']):s['note'] for s in scenes}; byid={str(s['index']):s for s in scenes}
        for i,s in byid.items():table.insert('','end',iid=i,values=(s['name'],s['note'],s['attrs'].get('LPMidiOutTrigger',''),s['attrs'].get('LPMidiOutTriggerOff','')))
        table.selection_set(table.get_children()); bar=ttk.Frame(w); bar.pack(fill='x'); note=tk.StringVar(); ttk.Entry(bar,textvariable=note,width=5).pack(side='left')
        def renote():
            ids=table.selection(); n=int(note.get())
            if len(ids)!=1 or not 0<=n<64:raise ValueError('Выберите одну сцену и Note 0–63')
            notes[ids[0]]=n; table.set(ids[0],'note',n)
        ttk.Button(bar,text='Назначить Note',command=lambda:self.safe(renote)).pack(side='left'); ttk.Button(bar,text='Все сцены',command=lambda:table.selection_set(table.get_children())).pack(side='left')
        def selected():
            ids=table.selection()
            if not ids:raise ValueError('Выберите сцены')
            if len(set(notes.values()))!=len(notes):raise ValueError('Конфликт MIDI Note')
            return ids
        def importpads():
            ids=selected(); self.commit(); pads=copy.deepcopy(self.d['pads'])
            for i in ids:
                n=notes[i]; s=byid[i]; p=pads[n]; p.update(label=s['name'],managed=True)
                if not p['color']:p.update(color=s['color'],level=0,active_level=6)
            self.replace_pads(pads)
        def export():
            ids=selected(); changes={int(i):notes[i] for i in ids}; out=cq5.patch(raw,changes)
            if not messagebox.askyesno('Предпросмотр','\n'.join(f"{byid[i]['name']}: {byid[i]['note']} → {notes[i]}; ON 7, OFF 1, Velocity 3, Feedback OFF" for i in ids)):return
            dest=filedialog.asksaveasfilename(defaultextension='.cq5',initialfile=Path(path).stem+'_APC.cq5',filetypes=[('CQ5','*.cq5')]);
            if not dest:return
            if Path(dest).resolve()==Path(path).resolve():raise ValueError('Выберите новый файл, оригинал не изменяется')
            if Path(path).read_bytes()!=raw:raise ValueError('Исходник изменился, откройте его заново')
            backup=Path(path).with_name(Path(path).name+'.'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.bak'); shutil.copy2(path,backup); Path(dest).write_bytes(out); self.vars['project'].set(dest); self.store(); messagebox.showinfo('CQ5','Копия сохранена. Проверьте её в PRO DMX перед использованием.')
        ttk.Button(w,text='Импорт названий и цветов выбранных сцен',command=lambda:self.safe(importpads)).pack(fill='x'); ttk.Button(w,text='Экспорт CQ5 с исправленными MIDI ON/OFF',command=lambda:self.safe(export)).pack(fill='x')
    def safe(self,fn):
        try: fn()
        except Exception as e: self.status.set(str(e)); messagebox.showerror('APC Lighting Manager',str(e))
    def refresh(self):
        ins=mido.get_input_names(); outs=mido.get_output_names()
        for k,ns in [('hardware_in',ins),('hardware_out',outs),('virtual_in',outs),('virtual_out',ins)]:
            widget=getattr(self,k+'_widget',None)
            if widget is not None and widget.winfo_exists(): widget['values']=ns
            try: self.vars[k].set(pick(ns,self.vars[k].get(),k.startswith('hardware')))
            except RuntimeError: pass
    def browse(self,k):
        p=filedialog.askopenfilename(filetypes=[('EXE','*.exe'),('Все файлы','*.*')] if k=='exe' else [('Все файлы','*.*')]);
        if p:self.vars[k].set(p)
    def pad_name21(self,n):
        for i,note in self.notes14().items():
            if note==n:return self.doc['scenes'][i]['name'] or self.d['pads'][n]['label']
        return self.d['pads'][n]['label']
    def redraw(self):
        scene_names={n:self.doc['scenes'][i]['name'] for i,n in self.notes14().items() if n is not None}
        for n,b in self.buttons.items():
            p=self.d['pads'][n]; name=scene_names.get(n) or p['label']; c=COLORS[p['color']]; rgb=[int(c[i:i+2],16) for i in (0,2,4)]; factor=max(.27,LEVELS[p['level']]/100); bg='#'+''.join(f'{max(28,int(x*factor)):02x}' for x in rgb); fg='black' if sum(int(bg[i:i+2],16) for i in (1,3,5))>460 else 'white'; b.configure(bg=bg,fg=fg,activebackground=bg,relief='sunken' if n==self.sel or n in self.multi else 'raised',text=f'{n}\n{name[:18]}'+('…' if len(name)>18 else '') if name else str(n))
    def select(self,n):
        if getattr(self,'selection_loaded',False): self.commit()
        self.sel=n; self.multi={n}; self.anchor=n; self.selection_loaded=True; p=self.d['pads'][n]; self.title.configure(text=f'Кнопка MIDI Note {n}'); self.label.set(p['label']); self.level.set(str(LEVELS[p['level']])+'%'); self.active_level.set(str(LEVELS[p['active_level']])+'%'); self.managed.set(p['managed']); self.color(p['color']); self.redraw(); self.update_scene()
    def color(self,i):
        self.color_var.set(i); self.preview.configure(text=f'Velocity {i}  •  #{COLORS[i]}')
    def commit(self):
        p=dict(color=self.color_var.get(),level=LEVELS.index(int(self.level.get().strip('%'))),label=self.label.get(),active_level=LEVELS.index(int(self.active_level.get().strip('%'))),managed=self.managed.get())
        if p!=self.d['pads'][self.sel]: self.remember(); self.d['pads'][self.sel]=p
        self.redraw()
    def store(self):
        self.commit(); self.d.update({k:v.get() for k,v in self.vars.items()}); self.d['mode']=self.mode.get(); save(self.d);
        if self.bridge and self.bridge.thread.is_alive(): self.bridge.commands.put(('config',copy.deepcopy(self.d['pads'])))
        self.status.set('Сохранено: '+str(CONFIG))
    def test(self):
        self.store(); n=self.sel; p=self.d['pads'][n]
        if self.bridge and self.bridge.thread.is_alive(): self.bridge.commands.put((n,p))
        else:
            with mido.open_output(pick(mido.get_output_names(),self.d['hardware_out'],True)) as out: out.send(msg(n,p)); time.sleep(.05)
    def apply(self):
        self.store()
        if self.bridge and self.bridge.thread.is_alive():
            for n,p in enumerate(self.d['pads']): self.bridge.commands.put((n,p))
        else: direct(self.d)
        self.status.set('Начальная подсветка отправлена')
    def start(self,launch_pro=True):
        if self.watching:
            if launch_pro:launch(self.d); return
            raise RuntimeError('Автоматическое наблюдение уже запущено')
        if self.bridge and self.bridge.thread.is_alive(): raise RuntimeError('Сначала остановите действующий мост')
        self.store()
        if self.d['mode']=='direct':
            if not launch_pro: raise RuntimeError('Выберите режим MIDI-мост')
            direct(self.d); launch(self.d); self.status.set('PRO DMX запущен, MIDI-порт освобождён')
        else:
            if self.bridge and self.bridge.thread.is_alive(): raise RuntimeError('Мост уже запущен')
            self.launch_pending=launch_pro; self.bridge=Bridge(self.d,self.events); self.bridge.thread.start(); self.status.set('Подключение моста…'); self.root.after(100,self.wait_bridge)
    def wait_bridge(self):
        if not self.bridge or self.bridge.stop.is_set(): return
        if not self.bridge.ready.is_set(): self.root.after(100,self.wait_bridge); return
        if self.bridge.error: messagebox.showerror('MIDI',self.bridge.error); return
        if self.launch_pending:
            try: launch(self.d)
            except Exception as e: self.status.set(str(e)); messagebox.showerror('PRO DMX',str(e)); return
        if '--launch' in sys.argv and self.launch_pending: self.hide()
    def stop_bridge(self):
        self.watching=False
        self.cancel_learn21()
        if hasattr(self,"timer_jobs"):self.cancel_timers()
        if getattr(self,'watch_timer',None):
            self.root.after_cancel(self.watch_timer); self.watch_timer=None
        if self.bridge:
            self.bridge.stop.set(); self.bridge.thread.join(timeout=2); self.status.set('Мост остановлен' if not self.bridge.thread.is_alive() else 'Мост завершает работу')
    def poll(self):
        try:
            while True:
                event=self.events.get_nowait()
                if isinstance(event,tuple) and event[0]=='learn21':
                    cb=getattr(self,'learn_callback21',None);self.learn_callback21=None
                    if cb:self.safe(lambda:cb(event[1]))
                    continue
                if isinstance(event,tuple) and event[0]=='hardware':
                    m=event[1]
                    if m.type=='control_change' and 48<=m.control<=56:self.live_cc[m.control-48]=m.value
                    continue
                if isinstance(event,tuple) and event[0]=='remote':
                    if self.remote:
                        try:self.live_send(event[1])
                        except Exception as e:self.status.set(str(e))
                    continue
                if isinstance(event,tuple) and event[0]=='midi':
                    self.loglines.append(time.strftime('%H:%M:%S ')+event[1]); self.loglines=self.loglines[-2000:]
                    if getattr(self,'logwidget',None) and self.logwidget.winfo_exists():
                        self.logwidget.insert('end',self.loglines[-1]+'\n'); self.logwidget.see('end')
                    continue
                if isinstance(event,tuple):
                    self.root.deiconify(); self.root.lift()
                    if event[1]=='quit':
                        if self.quit(): return
                else: self.status.set(event)
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def hide(self):
        if self.tray is None:
            import pystray
            from PIL import Image, ImageDraw
            im=Image.new('RGB',(64,64),'#20242c'); dr=ImageDraw.Draw(im)
            for i in range(16):
                x=5+(i%4)*14; y=5+(i//4)*14; dr.rectangle((x,y,x+10,y+10),fill=['#52d68a','#ffffff','#439aff','#e9b94e'][i%4])
            if self.icon_path.exists():
                with Image.open(self.icon_path) as source: im=source.convert('RGBA')
            self.tray=pystray.Icon('APC Manager',im,'APC Lighting Manager',menu=pystray.Menu(pystray.MenuItem('Открыть',lambda *_:self.events.put(('tray','show')),default=True),pystray.MenuItem('Выход',lambda *_:self.events.put(('tray','quit')))))
            self.tray.run_detached()
        self.root.withdraw()
    def close(self):
        if self.watching or (self.bridge and self.bridge.thread.is_alive()): self.hide()
        else: self.quit()
    def quit(self):
        if self.doc and self.doc['dirty'] and not messagebox.askyesno('CQ5','Есть несохранённые изменения проекта. Выйти без сохранения CQ5?'):return
        if self.bridge and self.bridge.thread.is_alive() and not messagebox.askyesno('Закрыть?','Мост обслуживает MIDI PRO DMX. Отключить панель?'): return
        self.stop_bridge()
        if self.remote:self.remote.shutdown();self.remote.server_close()
        if self.tray: self.tray.stop()
        self.root.destroy(); return True

def main():
    if '--self-test' in sys.argv:
        assert note_at(0,3)==59 and note_at(7,0)==0
        assert msg(59,dict(color=3,level=6)).bytes()==[0x96,59,3]
        assert msg(59,dict(color=3,level=0)).bytes()==[0x90,59,3]
        pads=defaults()['pads']; pads[59].update(managed=True,active_level=6); active=[False]*64
        assert translate(mido.Message('note_on',channel=6,note=59,velocity=21),pads,active).bytes()==[0x96,59,3] and active[59]
        assert translate(mido.Message('note_on',channel=0,note=59,velocity=5),pads,active).bytes()==[0x90,59,3] and not active[59]
        assert translate(mido.Message('note_off',note=59),pads,active).bytes()==[0x90,59,3]
        cc=mido.Message('control_change',control=48,value=99); assert translate(cc,pads,active)==cc
        print('OK: palette, mapping, MIDI bytes, ON/OFF, CC passthrough'); return
    if sys.platform=='win32':
        import ctypes
        mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\APCLightingManager12')
        if ctypes.windll.kernel32.GetLastError()==183:return
    if '--watch' in sys.argv:
        root=tk.Tk(); a=App(root); root.after(100,a.hide); root.after(200,lambda:a.safe(a.begin_watch) if a.d.get('watch') else None); root.mainloop(); return
    if '--launch' in sys.argv:
        d=load()
        if d['mode']=='direct': direct(d); launch(d); return
        root=tk.Tk(); a=App(root); root.after(200,lambda:a.safe(a.start)); root.mainloop(); return
    root=tk.Tk(); a=App(root); root.after(200,lambda:a.safe(a.begin_watch) if a.d.get('watch') else None); root.mainloop()
if __name__=='__main__': main()
