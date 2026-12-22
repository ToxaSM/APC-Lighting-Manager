"""Live controls, profiles, and authenticated local web remote."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import copy, json, secrets, threading, queue, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mido, studio

class LiveMixin:
    def setup20(self,menu):
        self.live_active=[False]*64; self.live_cc=[0]*9; self.live_window=None; self.remote=None; self.remote_state={}; self.operator=False; self.virtual_bank=list(range(64))
        self.d.setdefault('profiles',{}); self.d.setdefault('macros',{}); self.d.setdefault('theme','light')
        m=tk.Menu(menu,tearoff=False); menu.add_cascade(label='Управление сценами',menu=m)
        for name,fn in [('Монитор сцен',self.live20),('Макросы',self.macros20),('Профили мероприятий',self.profiles20),('Удалённое управление',self.remote20),('Режим оператора',self.operator20),('Светлая / тёмная тема',self.theme20),('Диагностика',self.diagnostic20)]:m.add_command(label=name,command=lambda fn=fn:self.safe(fn))
        self.theme20(False); self.root.after(200,self.live_tick20)
    def live_send(self,n):
        if n is None:return
        self.require_live20(); self.bridge.commands.put(('send',mido.Message('note_on',channel=0,note=n,velocity=127))); self.bridge.commands.put(('send',mido.Message('note_off',channel=0,note=n,velocity=0)))
    def require_live20(self):
        if not self.bridge or not self.bridge.thread.is_alive() or not self.bridge.ready.is_set() or self.bridge.error or self.bridge.dark:raise RuntimeError('PRO DMX / MIDI-мост не готов')
    def cc20(self,i,v):
        if int(float(v))==self.live_cc[i]:return
        self.require_live20(); self.live_cc[i]=int(float(v)); self.bridge.commands.put(('send',mido.Message('control_change',channel=0,control=48+i,value=int(float(v)))))
    def live20(self):
        if self.live_window and self.live_window.winfo_exists():self.live_window.lift();return
        w=self.live_window=tk.Toplevel(self.root);w.title('Монитор сцен — APC');self.live_buttons={};self.live_sliders=[]
        g=ttk.Frame(w,padding=8);g.pack();
        for r in range(8):
            for c in range(8):
                n=(7-r)*8+c
                b=studio.Pad(g,self,n,76,54,lambda n=n:self.safe(lambda:self.live_send(self.virtual_bank[n])))
                b.grid(row=r,column=c,padx=3,pady=3);self.live_buttons[n]=b
        f=ttk.Frame(w);f.pack();
        for i in range(9):
            a=ttk.Frame(f);a.pack(side='left');ttk.Label(a,text='Master' if i==8 else str(i+1)).pack();s=tk.Scale(a,from_=127,to=0,length=110,bg=self.ink[1],fg=self.ink[4],troughcolor=self.ink[2],activebackground=self.ink[6],highlightthickness=0,bd=0,sliderrelief='flat',command=lambda v,i=i:self.safe(lambda:self.cc20(i,v)));s.pack();self.live_sliders.append(s)
        self.live_status=ttk.Label(w,text='');self.live_status.pack();self.live_macros=ttk.Frame(w);self.live_macros.pack();
        for name in self.d['macros']:ttk.Button(self.live_macros,text=name,command=lambda n=name:self.safe(lambda:self.run_macro20(n))).pack(side='left')
    def live_tick20(self):
        previous=self.live_active
        b=self.bridge; self.live_active=list(b.active) if b and b.thread.is_alive() and not b.dark else [False]*64
        status='Мост выключен'
        if b and b.thread.is_alive():
            status='Ожидание APC' if not b.ready.is_set() else ('Ожидание PRO DMX' if b.dark else '●  MIDI-мост подключён')
        self.connection.configure(text=status)
        if previous!=self.live_active:self.redraw()
        if self.live_window and self.live_window.winfo_exists():
            for slot,w in self.live_buttons.items():
                n=self.virtual_bank[slot]
                color=self.d['pads'][n]['color'] if n is not None else 0
                state=(n,self.pad_name21(n) if n is not None else '',color,self.live_active[n] if n is not None else False,self.ink)
                if getattr(w,'last',None)!=state:
                    w.last=state;w.note=n if n is not None else '–'
                    w.draw(state[1],'#'+self.palette20[color] if color else None,state[3],n is not None,state[3])
            for i,s in enumerate(self.live_sliders):
                if s.get()!=self.live_cc[i]:
                    cmd=s.cget('command');s.configure(command='');s.set(self.live_cc[i]);s.configure(command=cmd)
            self.live_status.configure(text='Состояния по MIDI Feedback / Output; не прямое чтение DMX')
        self.remote_state={'pads':[{'note':n,'label':self.pad_name21(n),'active':self.live_active[n]} for n,p in enumerate(self.d['pads'])],'cc':list(self.live_cc)}
        self.root.after(200,self.live_tick20)
    def macros20(self):
        name=simpledialog.askstring('Макрос','Имя макроса');
        if not name:return
        raw=simpledialog.askstring('Макрос','Номера кнопок через запятую (переключение сцен, 0–63)',initialvalue=','.join(map(str,self.d['macros'].get(name,[]))))
        if raw is None:return
        notes=[int(x.strip()) for x in raw.split(',') if x.strip()];
        if any(not 0<=n<64 for n in notes) or len(notes)>64:raise ValueError('Неверные номера')
        if not notes:self.d['macros'].pop(name,None)
        else:self.d['macros'][name]=notes
        self.store()
    def run_macro20(self,name):
        self.require_live20()
        for n in self.d['macros'][name]:self.live_send(n)
    def profiles20(self):
        w=tk.Toplevel(self.root);w.title('Профили мероприятий'); lb=tk.Listbox(w,width=45);lb.pack();
        for n in self.d['profiles']:lb.insert('end',n)
        def save_profile():
            name=simpledialog.askstring('Профиль','Название');
            if not name:return
            self.store();self.d['profiles'][name]=copy.deepcopy({k:self.d[k] for k in ('pads','project','macros')});self.store();w.destroy()
        def restore():
            if self.bridge and self.bridge.thread.is_alive():raise ValueError('Остановите мост и закройте PRO DMX')
            import psutil
            if any((p.info.get('name') or '').casefold()==self.d['process'].casefold() for p in psutil.process_iter(['name'])):raise ValueError('Закройте PRO DMX')
            if self.doc and self.doc['dirty']:raise ValueError('Сохраните изменения CQ5')
            p=copy.deepcopy(self.d['profiles'][lb.get(lb.curselection()[0])]);self.d.update(p);self.vars['project'].set(p['project']);self.doc=None
            if p['project']:self.load_project14(p['project'])
            self.selection_loaded=False;self.select(self.sel);self.store();w.destroy()
        ttk.Button(w,text='Сохранить текущий',command=lambda:self.safe(save_profile)).pack();ttk.Button(w,text='Загрузить выбранный',command=lambda:self.safe(restore)).pack()
    def operator20(self):
        self.operator=True;self.live20(); self.root.withdraw(); self.live_window.protocol('WM_DELETE_WINDOW',self.root.deiconify); self.live_window.grab_set()
        def unlock():
            if not self.pin_check():return
            self.operator=False;self.live_window.grab_release();self.live_window.destroy();self.root.deiconify()
        self.live_window.protocol('WM_DELETE_WINDOW',unlock)
    def theme20(self,toggle=True):
        if toggle:self.d['theme']='dark' if self.d['theme']=='light' else 'light'
        studio.theme(self)
        if toggle:
            self.store()
    def diagnostic20(self):
        messagebox.showinfo('Диагностика','MIDI входы:\n'+'\n'.join(mido.get_input_names())+'\n\nMIDI выходы:\n'+'\n'.join(mido.get_output_names())+'\n\nCQ5: '+self.vars['project'].get())
    def remote20(self):
        if self.remote:self.remote.shutdown();self.remote.server_close();self.remote=None;messagebox.showinfo('Web','Сервер остановлен');return
        if not messagebox.askyesno('Web','Разрешить управление светом из доверенной локальной сети? HTTP без шифрования. Не открывайте порт в интернет.'):return
        token=secrets.token_urlsafe(24);app=self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=='/':
                    self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(WEB.encode());return
                if self.path!='/state' or self.headers.get('Authorization')!='Bearer '+token:self.send_error(403);return
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(app.remote_state).encode())
            def do_POST(self):
                if self.path!='/command' or self.headers.get('Authorization')!='Bearer '+token:self.send_error(403);return
                try:
                    size=int(self.headers.get('Content-Length','0'));assert 0<size<=256;d=json.loads(self.rfile.read(size));n=d['note'];assert type(n)==int and 0<=n<64;app.events.put(('remote',n));self.send_response(202);self.end_headers()
                except Exception:self.send_error(400)
            def log_message(self,*a):pass
        self.remote=ThreadingHTTPServer(('0.0.0.0',8765),Handler);threading.Thread(target=self.remote.serve_forever,daemon=True).start();messagebox.showinfo('Web','Откройте http://IP-компьютера:8765\nКлюч доступа: '+token)
WEB='''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><style>body{background:#20232b;color:white;font:16px sans-serif}#g{display:grid;grid-template-columns:repeat(8,1fr);gap:4px}button{aspect-ratio:1;background:#444;color:white;border:0;border-radius:5px;overflow:hidden;font-size:10px}button.on{background:#298c59}</style><h2>APC Live</h2><input id=k type=password placeholder="Ключ доступа"><button onclick="refresh()">OK</button><div id=g></div><script>let busy=false;async function refresh(){if(busy)return;busy=true;try{let r=await fetch('/state',{headers:{Authorization:'Bearer '+k.value}});if(!r.ok)return;let d=await r.json();g.replaceChildren();for(let i=0;i<64;i++){let p=d.pads[(7-Math.floor(i/8))*8+i%8];if(!p)continue;let b=document.createElement('button');b.textContent=p.note+' '+p.label;b.className=p.active?'on':'';b.onclick=()=>fetch('/command',{method:'POST',headers:{Authorization:'Bearer '+k.value,'Content-Type':'application/json'},body:JSON.stringify({note:p.note})});g.append(b)}}finally{busy=false}}setInterval(refresh,1000)</script>'''
