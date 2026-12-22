"""Visual editor for existing CQ5 controls. No Note commands are sent by faders."""
import tkinter as tk
from tkinter import ttk, messagebox
import copy, studio

FADERS=range(48,57)

def fader_name(cc):
    return 'Master' if cc==56 else f'Фейдер {cc-47}'

def apply_mapping(mapping, cc, ctrl):
    """Move or swap controls without leaving duplicate CC bindings."""
    result=dict(mapping)
    old=next((i for i,v in result.items() if v==cc),None)
    if ctrl==old:return result
    prior=result.get(ctrl)
    if old is not None:result[old]=prior if ctrl is not None else None
    if ctrl is not None:result[ctrl]=cc
    return result

def capture_matches(kind,m):
    return (kind=='fader' and m.type=='control_change' and m.channel==0 and m.control in FADERS) or (kind=='pad' and m.type=='note_on' and m.velocity>0 and 0<=m.note<64)

class MixerMixin:
    def mixers21(self):
        self.needdoc()
        if getattr(self,'mixer_window',None) and self.mixer_window.winfo_exists():
            self.mixer_window.lift();return
        doc=self.doc
        rows=[r for r in doc['ctrl'] if r['supported']]
        if not rows:raise ValueError('В CQ5 нет поддерживаемых регуляторов')
        mapping={r['index']:doc['ccs'].get(r['index'],r['note']) for r in rows}
        original=dict(mapping); targets={r['index']:list(doc.get('targets',{}).get(r['index'],r['targets'])) for r in rows if r.get('targets') is not None}
        original_targets=copy.deepcopy(targets)
        notes=self.notes14()
        bynote={n:i for i,n in notes.items() if n is not None}
        w=self.mixer_window=tk.Toplevel(self.root);w.title('Микшеры PRO DMX — назначение фейдеров');w.geometry('970x680');w.minsize(890,655);w.transient(self.root);w.grab_set()
        outer=ttk.Frame(w,padding=12);outer.pack(fill='both',expand=True)
        bottom=ttk.Frame(outer);bottom.pack(side='bottom',fill='x',pady=(6,0))
        ttk.Label(outer,text='1. Выберите физический ползунок',font=('Segoe UI',12,'bold')).pack(anchor='w')
        bar=ttk.Frame(outer);bar.pack(fill='x',pady=6)
        chosen=tk.IntVar(value=48)
        slot_buttons=[]
        for cc in FADERS:
            b=ttk.Button(bar,text=fader_name(cc),style='Slot.TButton',command=lambda cc=cc:(chosen.set(cc),refresh()));b.pack(side='left',expand=True,fill='x',padx=2);slot_buttons.append(b)
        learn_var=tk.StringVar(value='Определить физический фейдер (MIDI Learn)')
        def learn():
            self.arm_learn21('fader',lambda m:(chosen.set(m.control),refresh(),learn_var.set('Обнаружен '+fader_name(m.control))))
            learn_var.set('Передвиньте фейдер APC — сообщение не отправляется в PRO DMX')
        learnbar=ttk.Frame(outer);learnbar.pack(fill='x')
        ttk.Button(learnbar,textvariable=learn_var,command=lambda:self.safe(learn)).pack(side='left')
        def cancel_learning():
            self.cancel_learn21();learn_var.set('Определить физический фейдер (MIDI Learn)')
        ttk.Button(learnbar,text='Отменить обучение',command=cancel_learning).pack(side='left',padx=5)
        ttk.Label(outer,text='2. Выберите существующий регулятор PRO DMX',font=('Segoe UI',12,'bold')).pack(anchor='w',pady=(6,2))
        opts=['Не назначен']+[f"{r['index']+1}. {r['name']}"+(' · диммер' if r.get('targets') is not None else '') for r in rows]
        cb=ttk.Combobox(outer,values=opts,state='readonly',width=48);cb.pack(fill='x')
        def current():return next((i for i,v in mapping.items() if v==chosen.get()),None)
        def select_ctrl(e=None):
            nonlocal mapping
            i=cb.current();mapping=apply_mapping(mapping,chosen.get(),rows[i-1]['index'] if i>0 else None);refresh()
        cb.bind('<<ComboboxSelected>>',select_ctrl)
        ttk.Label(outer,text='3. Отметьте сцены, яркостью которых управляет диммер',font=('Segoe UI',12,'bold')).pack(anchor='w',pady=(6,2))
        info=tk.StringVar();ttk.Label(outer,textvariable=info,wraplength=860).pack(anchor='w')
        body=ttk.Frame(outer);body.pack(fill='both',expand=True,pady=5)
        grid=ttk.Frame(body);grid.pack(side='left',anchor='n')
        side=ttk.Frame(body);side.pack(side='right',fill='both',expand=True,padx=(12,0))
        summary=ttk.Label(side,style='Title.TLabel');summary.pack(anchor='w',pady=6)
        selected=tk.Listbox(side,width=32,height=12,bd=0,highlightthickness=0,font=('Segoe UI',-14));selected.pack(fill='both',expand=True)
        btns={}
        def toggle(n):
            i=current();j=bynote.get(n)
            if i not in targets or j is None:return
            if j in targets[i]:targets[i].remove(j)
            else:targets[i].append(j)
            refresh()
        for r in range(8):
            for c in range(8):
                n=(7-r)*8+c
                b=studio.Pad(grid,self,n,64,44,lambda n=n:toggle(n))
                b.grid(row=r,column=c,padx=2,pady=2);btns[n]=b
        def refresh():
            i=current();cb.current(next((k+1 for k,r in enumerate(rows) if r['index']==i),0));ids=targets.get(i,[])
            summary.configure(text=f'{fader_name(chosen.get())}   ·   Сцен {len(ids)}')
            for cc,button in zip(FADERS,slot_buttons):
                button.state(['selected' if cc==chosen.get() else '!selected'])
            selected.delete(0,'end')
            for j in ids:selected.insert('end',doc['scenes'][j]['name']+(' (без кнопки)' if notes.get(j) is None else ''))
            info.set(('Рамкой выделены выбранные сцены. Новые связи: Start/Stop/Level 0/0/50. Сцены без кнопки сохраняются.' if i in targets else 'Выберите диммер с поддерживаемым списком сцен. Другие регуляторы можно привязать к CC, но не менять их список.'))
            for n,b in btns.items():
                j=bynote.get(n);name=doc['scenes'][j]['name'] if j is not None else ''
                b.draw(name,self.ink[6] if j in ids else None,j in ids,i in targets and j is not None)
        def close():
            self.cancel_learn21();w.grab_release();w.destroy()
        def apply():
            if self.doc is not doc:raise ValueError('Проект изменился; откройте редактор снова')
            changes={i:v for i,v in mapping.items() if v!=original[i]}
            groups={i:v for i,v in targets.items() if v!=original_targets[i]}
            if any(not v for v in groups.values()):raise ValueError('У диммера должна остаться хотя бы одна сцена')
            if changes or groups:
                self.remember();doc['ccs'].update(changes);doc.setdefault('targets',{}).update(groups);doc['dirty']=True
                self.update_scene();self.status.set('Микшеры изменены. Сохраните CQ5 и откройте его в PRO DMX.')
            close()

        ttk.Button(bottom,text='Применить к проекту',style='Primary.TButton',command=lambda:self.safe(apply)).pack(side='right')
        ttk.Button(bottom,text='Отмена',command=close).pack(side='right',padx=8)
        ttk.Label(bottom,text='Изменения вступят в силу после сохранения и открытия CQ5.').pack(side='left')
        w.protocol('WM_DELETE_WINDOW',close);refresh()
