"""Extra operator controls. Banks map physical pads to existing project notes."""
import hashlib, hmac, secrets, copy, json
from tkinter import simpledialog, messagebox, ttk
import tkinter as tk

def pin_hash(pin,salt):
    return hashlib.pbkdf2_hmac('sha256',pin.encode(),bytes.fromhex(salt),200_000).hex()

class ExtraMixin:
    def extras_setup(self,menu):
        self.d.setdefault('banks',{}); self.d.setdefault('admin_pin',None)
        self.d.setdefault('extra_inputs',[]); self.timer_jobs=[]
        m=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Дополнительно',menu=m)
        for label,fn in [('Банки кнопок…',self.banks20),('Таймер сцен…',self.timer20),('Отменить таймеры',self.cancel_timers),('PIN администратора…',self.pin20),('Дополнительные MIDI-входы…',self.extra_ports)]:
            m.add_command(label=label,command=lambda fn=fn:self.safe(fn))
    def pin_check(self):
        record=self.d.get('admin_pin')
        if not record:return True
        pin=simpledialog.askstring('Администратор','Введите PIN',show='*')
        return pin is not None and hmac.compare_digest(pin_hash(pin,record['salt']),record['hash'])
    def pin20(self):
        if not self.pin_check():raise ValueError('Неверный PIN')
        pin=simpledialog.askstring('PIN','Новый PIN (4–12 цифр, пустой — отключить)',show='*')
        if pin is None:return
        if pin and (not pin.isdigit() or not 4<=len(pin)<=12):raise ValueError('PIN: 4–12 цифр')
        if pin:
            salt=secrets.token_hex(16);self.d['admin_pin']={'salt':salt,'hash':pin_hash(pin,salt)}
        else:self.d['admin_pin']=None
        self.store()
    def banks20(self):
        w=tk.Toplevel(self.root);w.title('Банки виртуальной панели')
        box=ttk.Combobox(w,values=['Основной']+list(self.d['banks']),state='readonly');box.pack(fill='x');box.current(0)
        def create():
            name=simpledialog.askstring('Банк','Название')
            if not name or name=='Основной':return
            x=simpledialog.askstring('Банк','Ноты в порядке кнопок (0–63 через запятую, до 64)')
            if x is None:return
            notes=[int(v.strip()) for v in x.split(',') if v.strip()]
            if not notes or len(notes)>64 or len(set(notes))!=len(notes) or any(not 0<=n<64 for n in notes):raise ValueError('Неверный список нот')
            self.d['banks'][name]=notes;self.store();w.destroy()
        def apply():
            self.virtual_bank=list(self.d['banks'].get(box.get(),range(64)))
            self.virtual_bank += [None]*(64-len(self.virtual_bank));w.destroy()
        ttk.Button(w,text='Создать / изменить',command=lambda:self.safe(create)).pack()
        ttk.Button(w,text='Выбрать для монитор сцен',command=lambda:self.safe(apply)).pack()
    def timer20(self):
        self.require_live20()
        raw=simpledialog.askstring('Таймер','Note, задержка в секундах (например 59,10)')
        if not raw:return
        n,delay=map(int,raw.split(','))
        if not 0<=n<64 or not 1<=delay<=3600:raise ValueError('Note 0–63, задержка 1–3600 секунд')
        b=self.bridge
        def fire():
            if self.bridge is b and b.thread.is_alive() and not b.dark:
                try:self.live_send(n)
                except Exception as e:self.status.set(str(e))
        self.timer_jobs.append(self.root.after(delay*1000,fire))
    def cancel_timers(self):
        for j in self.timer_jobs:
            try:self.root.after_cancel(j)
            except tk.TclError:pass
        self.timer_jobs.clear()
    def extra_ports(self):
        if self.bridge and self.bridge.thread.is_alive():raise ValueError('Остановите мост перед изменением входов')
        import mido
        w=tk.Toplevel(self.root);w.title('Дополнительные физические MIDI-входы')
        lb=tk.Listbox(w,selectmode='multiple',width=65,exportselection=False);lb.pack()
        names=[n for n in mido.get_input_names() if n!=self.vars['hardware_in'].get() and not any(x in n.casefold() for x in ('apc_to_prodmx','prodmx_to_apc','loopmidi')) and n!=self.vars['virtual_out'].get() and n!=self.vars['virtual_in'].get()]
        for i,n in enumerate(names):
            lb.insert('end',n)
            if n in self.d['extra_inputs']:lb.selection_set(i)
        def apply():
            self.d['extra_inputs']=[names[i] for i in lb.curselection()];self.store();w.destroy()
        ttk.Button(w,text='Сохранить',command=lambda:self.safe(apply)).pack()
