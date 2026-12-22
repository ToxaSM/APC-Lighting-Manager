import copy, datetime, shutil, os
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import project14
from ui21 import tip

class EditorMixin:
    def setup14(self,editor):
        self.doc=None; self.undo_stack=[]; self.redo_stack=[]; self.multi={59}; self.anchor=59; self.drag=None; self.learn=False
        ttk.Label(editor,text='Сцена из проекта CQ5').pack(anchor='w')
        self.scene_var=tk.StringVar(); self.scene_box=ttk.Combobox(editor,textvariable=self.scene_var,state='readonly',width=35); self.scene_box.pack(fill='x')
        ttk.Button(editor,text='Назначить / снять сцену',command=lambda:self.safe(self.assign_scene)).pack(fill='x')
        b=ttk.Button(editor,text='Определить кнопку (MIDI Learn)',command=lambda:self.safe(self.learn_start));b.pack(fill='x');tip(b,'Нажмите физическую кнопку APC: она выделится без запуска сцены')
        self.scene_status=tk.StringVar(value='Откройте проект CQ5 через меню Файл'); ttk.Label(editor,textvariable=self.scene_status,wraplength=300).pack(anchor='w')
        for n,b in self.buttons.items():
            tip(b,'Левый клик — настройка; правый — меню; перетаскивание правой кнопкой — обмен; Ctrl/Shift — выделение')
            b.bind('<Control-Button-1>',lambda e,n=n:self.multiselect(n,False)); b.bind('<Shift-Button-1>',lambda e,n=n:self.multiselect(n,True)); b.bind('<ButtonPress-3>',lambda e,n=n:self.drag_start(n)); b.bind('<ButtonRelease-3>',self.drag_end)
        self.root.bind('<Control-z>',lambda e:self.safe(self.undo14)); self.root.bind('<Control-y>',lambda e:self.safe(self.redo14))
    def snapshot(self):
        return copy.deepcopy((self.d['pads'],self.doc))
    def remember(self):
        self.undo_stack.append(self.snapshot()); self.undo_stack=self.undo_stack[-50:]; self.redo_stack.clear()
    def restore14(self,s):
        self.d['pads'],self.doc=copy.deepcopy(s); self.selection_loaded=False; self.select(self.sel); self.update_scene()
    def undo14(self):
        if self.undo_stack:self.redo_stack.append(self.snapshot()); self.restore14(self.undo_stack.pop())
    def redo14(self):
        if self.redo_stack:self.undo_stack.append(self.snapshot()); self.restore14(self.redo_stack.pop())
    def project_open14(self):
        if self.doc and self.doc['dirty'] and not messagebox.askyesno('CQ5','Отбросить несохранённые изменения проекта?'):return
        path=filedialog.askopenfilename(filetypes=[('PRO DMX','*.cq5')]);
        if path:self.load_project14(path)
    def load_project14(self,path):
        raw=Path(path).read_bytes(); scenes,ctrl=project14.inspect(raw)
        self.doc=dict(path=path,raw=raw,scenes=scenes,ctrl=ctrl,notes={},ccs={},releases={},targets={},dirty=False)
        self.undo_stack.clear();self.redo_stack.clear();self.update_scene()
    def notes14(self):
        if not self.doc:return {}
        return {r['index']:self.doc['notes'].get(r['index'],r['note']) for r in self.doc['scenes'] if r['supported']}
    def update_scene(self):
        if not hasattr(self,'scene_box'):return
        notes=self.notes14(); self.scene_ids=[None]+list(notes); rows=self.doc['scenes'] if self.doc else []
        vals=['Не назначена']+[f"{i+1}. {rows[i]['name']}"+(f' [Note {notes[i]}]' if notes[i] is not None else '') for i in notes]
        self.scene_box['values']=vals; found=next((i for i,n in notes.items() if n==self.sel),None); self.scene_box.current(self.scene_ids.index(found)); self.scene_status.set(('● Несохранённые изменения · ' if self.doc and self.doc['dirty'] else '')+(Path(self.doc['path']).name if self.doc else 'Откройте CQ5')); self.redraw()
    def needdoc(self):
        if not self.doc:raise ValueError('Откройте проект CQ5')
    def assign_scene(self):
        self.needdoc(); self.commit(); i=self.scene_ids[self.scene_box.current()]; notes=self.notes14(); old=next((k for k,v in notes.items() if v==self.sel),None); previous=notes.get(i)
        if i==old:return
        if not messagebox.askyesno('Назначение','Изменить MIDI-привязку? Занятые кнопки будут обменены, либо прежняя сцена будет снята.'):return
        self.remember(); d=self.doc['notes']; n=self.sel
        if old is not None:d[old]=previous if i is not None else None
        if i is not None:d[i]=n
        if previous is not None and previous!=n:
            self.d['pads'][previous],self.d['pads'][n]=self.d['pads'][n],self.d['pads'][previous]
            if old is None:self.d['pads'][previous]=dict(color=0,level=0,active_level=6,managed=False,label='')
        if i is None:self.d['pads'][n]=dict(color=0,level=0,active_level=6,managed=False,label='')
        else:
            r=self.doc['scenes'][i]; self.d['pads'][n].update(label=r['name'],color=r['color'],managed=True)
        self.doc['dirty']=True;self.selection_loaded=False;self.select(n);self.update_scene()
    def sync_pads14(self):
        self.needdoc();self.remember()
        for i,n in self.notes14().items():
            if n is not None:
                r=self.doc['scenes'][i];self.d['pads'][n].update(label=r['name'],managed=True)
                if not self.d['pads'][n]['color']:self.d['pads'][n]['color']=r['color']
        self.selection_loaded=False;self.select(self.sel)
    def multiselect(self,n,span):
        self.commit()
        if span:
            a,b=sorted((self.anchor,n));self.multi.update(range(a,b+1))
        else:
            self.multi.symmetric_difference_update({n});self.anchor=n
        if not self.multi:self.multi={n}
        self.redraw();return 'break'
    def mass14(self):
        self.remember(); p=dict(color=self.color_var.get(),level=self.levels14.index(int(self.level.get().strip('%'))),active_level=self.levels14.index(int(self.active_level.get().strip('%'))),managed=self.managed.get())
        for n in self.multi:self.d['pads'][n].update(p)
        self.selection_loaded=False;self.select(self.sel)
    def drag_start(self,n):self.drag=n
    def drag_end(self,e):
        w=self.root.winfo_containing(e.x_root,e.y_root); n=next((k for k,b in self.buttons.items() if b==w),None); a=self.drag;self.drag=None
        if n is None or a is None:return
        if a==n:
            self.select(n)
            menu=tk.Menu(self.root,tearoff=False)
            menu.add_command(label='Настроить кнопку',command=lambda:self.select(n))
            menu.add_command(label='Выбрать сцену…',command=lambda:(self.scene_box.focus_set(),self.scene_box.event_generate('<Down>')))
            menu.add_command(label='Проверить подсветку',command=lambda:self.safe(self.test))
            menu.add_command(label='Микшеры и фейдеры…',command=lambda:self.safe(self.mixers21))
            menu.add_separator();menu.add_command(label='Сбросить кнопку…',command=lambda:self.safe(self.delete_pad))
            try:menu.tk_popup(e.x_root,e.y_root)
            finally:menu.grab_release()
            return
        self.safe(lambda:self.swap14(a,n))
    def swap14(self,a,n):
        self.needdoc(); self.commit();self.remember(); notes=self.notes14()
        for i,v in notes.items():
            if v==a:self.doc['notes'][i]=n
            elif v==n:self.doc['notes'][i]=a
        self.d['pads'][a],self.d['pads'][n]=self.d['pads'][n],self.d['pads'][a]; self.doc['dirty']=True;self.selection_loaded=False;self.select(n)
    def arm_learn21(self,kind,callback):
        if not self.bridge or not self.bridge.thread.is_alive() or not self.bridge.ready.is_set() or self.bridge.error:raise ValueError('Сначала запустите MIDI-мост')
        self.cancel_learn21();self.learn_callback21=callback;self.bridge.arm_learn(kind)
        self.status.set('MIDI Learn: переместите фейдер или нажмите кнопку (15 секунд)')
        self.learn_job21=self.root.after(15000,self.cancel_learn21)
    def cancel_learn21(self):
        self.learn_callback21=None
        if getattr(self,'learn_job21',None):
            self.root.after_cancel(self.learn_job21);self.learn_job21=None
        if self.bridge:self.bridge.cancel_learn()
    def learn_start(self):
        if getattr(self,'learn_callback21',None):self.cancel_learn21();self.status.set('MIDI Learn отменён');return
        def found(m):
            self.select(m.note);self.status.set(f'Выбрана физическая кнопка {m.note}; сцена не запускалась')
        self.arm_learn21('pad',found)
    def faders14(self):
        self.needdoc();w=tk.Toplevel(self.root);w.title('Фейдеры APC · CC48–56');rows=[r for r in self.doc['ctrl'] if r['supported']]; opts=['Не назначен']+[f"{r['index']+1}. {r['name']}" for r in rows]; vars=[]
        for cc in range(48,57):
            f=ttk.Frame(w,padding=6);f.pack(fill='x');ttk.Label(f,text=f'Фейдер {cc-47} · CC {cc}').pack(side='left');b=ttk.Combobox(f,values=opts,state='readonly',width=30);b.pack(side='right');i=next((j+1 for j,r in enumerate(rows) if self.doc['ccs'].get(r['index'],r['note'])==cc),0);b.current(i);vars.append(b)
        def apply():
            picks=[b.current() for b in vars]; a=[i for i in picks if i];
            if len(a)!=len(set(a)):raise ValueError('Один регулятор назначен дважды')
            self.remember()
            for r in rows:
                if self.doc['ccs'].get(r['index'],r['note']) in range(48,57):self.doc['ccs'][r['index']]=None
            for cc,i in enumerate(picks,48):
                if i:self.doc['ccs'][rows[i-1]['index']]=cc
            self.doc['dirty']=True;self.update_scene();w.destroy()
        ttk.Button(w,text='Применить к черновику',command=lambda:self.safe(apply)).pack(pady=8)
    def groups14(self):
        self.needdoc();w=tk.Toplevel(self.root);w.title('Группы отключения сцен (Release List)'); ttk.Label(w,text='Выберите сцены одной группы. Существующие списки этих сцен будут заменены.').pack();lb=tk.Listbox(w,selectmode='extended',width=55,height=18,exportselection=False);lb.pack(fill='both',expand=True)
        for r in self.doc['scenes']:lb.insert('end',r['name'])
        def apply(clear=False):
            ids=list(lb.curselection())
            if len(ids)<(1 if clear else 2):raise ValueError('Выберите сцены')
            if not messagebox.askyesno('Release List','Заменить списки отключения выбранных сцен?'):return
            self.remember()
            for i in ids:self.doc['releases'][i]=[] if clear else [j for j in ids if j!=i]
            self.doc['dirty']=True;self.update_scene();w.destroy()
        ttk.Button(w,text='Создать взаимоисключение',command=lambda:self.safe(apply)).pack();ttk.Button(w,text='Снять Release List',command=lambda:self.safe(lambda:apply(True))).pack()
    def save_project14(self):
        self.needdoc();import psutil
        names={self.d.get('process','Pro2.exe').casefold(),Path(self.vars['exe'].get()).name.casefold(),'pro2.exe'}
        if any((p.info.get('name') or '').casefold() in names for p in psutil.process_iter(['name'])):raise ValueError('Закройте PRO DMX перед записью CQ5')
        d=self.doc;src=Path(d['path']);
        if src.read_bytes()!=d['raw']:raise ValueError('Проект изменился на диске. Откройте заново.')
        changes=dict(d['notes']);changes.update({i:n for i,n in self.notes14().items() if n is not None})
        out=project14.patch(d['raw'],changes,d['ccs'],d['releases'],d.get('targets',{})); dest=filedialog.asksaveasfilename(defaultextension='.cq5',initialfile=src.stem+'_APC.cq5',filetypes=[('CQ5','*.cq5')]);
        if not dest:return
        dest=Path(dest)
        if not messagebox.askyesno('CQ5',f'Записать {dest.name}? Будут сохранены назначения, группы микшеров и настройки MIDI ON/OFF всех назначенных сцен.'):return
        stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f');shutil.copy2(src,src.with_name(src.name+'.'+stamp+'.bak'))
        if dest.exists() and dest!=src:shutil.copy2(dest,dest.with_name(dest.name+'.'+stamp+'.bak'))
        temp=dest.with_name(dest.name+'.tmp');temp.write_bytes(out);os.replace(temp,dest);self.vars['project'].set(str(dest));self.load_project14(str(dest));self.store();messagebox.showinfo('CQ5','Сохранено. Проверьте проект в PRO DMX.')
