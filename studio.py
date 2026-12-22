"""Desktop presentation layer. All MIDI commands stay in the application."""
import tkinter as tk
from tkinter import ttk, font
from ui21 import tip

def theme(app):
    dark=app.d['theme']=='dark'
    bg,panel,tile,edge,fg,muted,accent,hover,danger=(
        ('#10141c','#191f2a','#242d3b','#374357','#f1f5fb','#a5b3c8','#5de4c2','#303e52','#ff9b9e')
        if dark else
        ('#e9eff5','#ffffff','#edf2f7','#c7d3de','#162338','#50637a','#087760','#dfe9f3','#a82737'))
    app.ink=(bg,panel,tile,edge,fg,muted,accent,hover,danger)
    s=ttk.Style(app.root)
    if s.theme_use()!='clam':s.theme_use('clam')
    s.configure('.',font=('Segoe UI',-13),foreground=fg,background=panel,
                bordercolor=edge,lightcolor=panel,darkcolor=panel,focuscolor=accent)
    s.configure('Page.TFrame',background=bg)
    s.configure('Page.TLabel',background=bg,foreground=muted)
    s.configure('Brand.TLabel',background=bg,foreground=fg,font=('Segoe UI',-22,'bold'))
    s.configure('Title.TLabel',font=('Segoe UI',-17,'bold'))
    s.configure('Muted.TLabel',foreground=muted,font=('Segoe UI',-12))
    s.configure('Accent.TLabel',foreground=accent,font=('Segoe UI',-13,'bold'))
    s.configure('TButton',background=tile,padding=(10,6),borderwidth=0,relief='flat',anchor='center')
    s.map('TButton',background=[('pressed',edge),('active',hover)],foreground=[('disabled',muted),('active',fg)])
    s.configure('Primary.TButton',background='#55dfbd',foreground='#082920',font=('Segoe UI',-13,'bold'))
    s.map('Primary.TButton',background=[('pressed','#35bc9e'),('active','#85efd3')],foreground=[('active','#082920')])
    s.configure('Danger.TButton',foreground=danger,background=panel,padding=(5,4))
    s.configure('Slot.TButton',padding=(4,6),width=8)
    s.map('Slot.TButton',background=[('selected','#55dfbd'),('active',hover)],foreground=[('selected','#082920'),('active',fg)])
    for name in ('TEntry','TCombobox'):
        s.configure(name,fieldbackground=tile,foreground=fg,insertcolor=fg,padding=5,arrowcolor=fg)
        s.map(name,fieldbackground=[('readonly',tile)],foreground=[('readonly',fg)])
    for name in ('TCheckbutton','TRadiobutton'):
        s.map(name,background=[('active',panel)],foreground=[('active',accent)])
    app.root.configure(bg=bg)
    for cls in ('Listbox','Text'):
        for k,v in {'background':tile,'foreground':fg,'selectBackground':'#226c62','selectForeground':'white'}.items():
            app.root.option_add('*'+cls+'.'+k,v)
    if hasattr(app,'scroll_area'):
        app.scroll_area.configure(bg=panel)
        app.logo.configure(bg=bg)
        app.redraw()
        app.color(app.color_var.get())

def rounded(c,x,y,w,h,r,fill):
    c.create_polygon(x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,x+w,y+h,
                     x+w-r,y+h,x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y,
                     smooth=True,splinesteps=12,fill=fill)

class Pad(tk.Canvas):
    def __init__(self,parent,app,n,width,height,action):
        super().__init__(parent,width=width,height=height,highlightthickness=0,bd=0,takefocus=True)
        self.app,self.note,self.w,self.h,self.action=app,n,width,height,action
        self.hot=False
        self.label=''
        self.enabled=True
        self.bind('<Button-1>',lambda e:self.invoke())
        self.bind('<space>',lambda e:self.invoke())
        self.bind('<Return>',lambda e:self.invoke())
        for seq in ('<Enter>','<FocusIn>'):self.bind(seq,lambda e:self.hover(True))
        for seq in ('<Leave>','<FocusOut>'):self.bind(seq,lambda e:self.hover(False))
    def invoke(self):
        if self.enabled:self.action()
    def cget(self,key):
        if key=='text':return str(self.note)+'\n'+self.label
        return super().cget(key)
    def hover(self,on):
        self.hot=on
        if hasattr(self,'args'):self.draw(*self.args)
    def draw(self,label,color,selected,enabled=True,active=False):
        self.args=(label,color,selected,enabled,active)
        self.label=label;self.enabled=enabled
        bg,panel,tile,edge,fg,muted,accent,hover,_=self.app.ink
        self.configure(background=panel,cursor='hand2' if enabled else 'arrow')
        self.delete('all')
        w,h=self.w,self.h
        rounded(self,0,0,w,h,9,accent if selected else muted if self.hot and enabled else edge)
        t=2 if selected else 1
        rounded(self,t,t,w-2*t,h-2*t,8,hover if (self.hot and enabled) or selected else tile)
        if color or label or selected:
            self.create_text(7,6,anchor='nw',text=str(self.note),font=('Segoe UI',-11,'bold'),fill=accent if selected else muted)
            if color:rounded(self,w-28,8,20,6,3,color)
            if active:self.create_oval(w-40,7,w-33,14,outline='',fill=accent)
            if label:
                face=self.app.pad_font
                lines=['']
                for char in ' '.join(label.split()):
                    if face.measure(lines[-1]+char)>w-10:
                        if len(lines)==2:
                            lines[-1]=lines[-1][:-1]+'…';break
                        lines.append('')
                    lines[-1]+=char
                self.create_text(w/2,(h+17)/2,text='\n'.join(x.strip() for x in lines),justify='center',fill=fg if enabled else muted,font=face)
        else:self.create_text(w/2,h/2,text=str(self.note),fill=muted if enabled else edge,font=('Segoe UI',-12))

def build(app,colors,levels):
    root=app.root
    theme(app)
    app.pad_font=font.Font(root=root,family='Segoe UI',size=-11,weight='bold')
    W=min(1140,root.winfo_screenwidth()-20);H=min(812,root.winfo_screenheight()-90)
    root.geometry(f'{W}x{H}');root.minsize(910,600)
    page=ttk.Frame(root,style='Page.TFrame',padding=(16,12));page.pack(fill='both',expand=True)
    head=ttk.Frame(page,style='Page.TFrame');head.pack(fill='x',pady=(0,12))
    logo=app.logo=tk.Canvas(head,width=34,height=34,bg=app.ink[0],highlightthickness=0)
    logo.pack(side='left',padx=(0,9))
    for i,c in enumerate(('#55dfbd','#7a91ff','#f2ad61','#55dfbd')):
        rounded(logo,1+i%2*17,1+i//2*17,14,14,4,c)
    ttk.Label(head,text='APC Lighting Manager',style='Brand.TLabel').pack(side='left')
    for name,fn,helptext,style in [
        ('Запустить PRO DMX',app.start,'Открыть PRO DMX в выбранном режиме','Primary.TButton'),
        ('Монитор',app.live20,'Управление сценами в реальном времени','TButton'),
        ('Микшеры',app.mixers21,'Назначение фейдеров и групп сцен','TButton'),
        ('Открыть CQ5',app.project_open14,'Открыть проект PRO DMX','TButton'),
        ('Тема',app.theme20,'Сменить светлую или тёмную тему','TButton')]:
        b=ttk.Button(head,text=name,style=style,command=lambda fn=fn:app.safe(fn))
        b.pack(side='right',padx=(6,0));tip(b,helptext)
    app.status=tk.StringVar(value='Готово')
    ttk.Label(page,textvariable=app.status,style='Page.TLabel',anchor='w').pack(side='bottom',fill='x',pady=(8,0))
    content=ttk.Frame(page,style='Page.TFrame');content.pack(fill='both',expand=True)
    left=ttk.Frame(content,padding=14);left.pack(side='left',fill='both',expand=True)
    line=ttk.Frame(left);line.pack(fill='x')
    ttk.Label(line,text='APC mini MK2',style='Title.TLabel').pack(side='left')
    app.connection=ttk.Label(line,style='Accent.TLabel');app.connection.pack(side='right')
    app.scene_status=tk.StringVar(value='Проект не открыт')
    ttk.Label(left,textvariable=app.scene_status,style='Muted.TLabel').pack(fill='x',pady=(4,8))
    grid=ttk.Frame(left);grid.pack(expand=True)
    width=min(78,(W-456)//8-6);height=min(64,(H-236)//8-6)
    for r in range(8):
        for c in range(8):
            n=(7-r)*8+c
            b=Pad(grid,app,n,width,height,lambda n=n:app.select(n))
            b.grid(row=r,column=c,padx=3,pady=3);app.buttons[n]=b
    foot=ttk.Frame(left);foot.pack(fill='x',pady=(8,0))
    app.count=ttk.Label(foot,style='Muted.TLabel');app.count.pack(side='left')
    ttk.Button(foot,text='Сохранить CQ5…',command=lambda:app.safe(app.save_project14)).pack(side='right')
    right=ttk.Frame(content,width=376);right.pack(side='right',fill='y',padx=(12,0));right.pack_propagate(False)
    area=app.scroll_area=tk.Canvas(right,highlightthickness=0,bg=app.ink[1])
    scroll=ttk.Scrollbar(right,command=area.yview);area.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y');area.pack(fill='both',expand=True)
    editor=ttk.Frame(area,padding=(14,12))
    item=area.create_window(0,0,anchor='nw',window=editor)
    editor.bind('<Configure>',lambda e:area.configure(scrollregion=area.bbox('all')))
    area.bind('<Configure>',lambda e:area.itemconfigure(item,width=e.width))
    def wheel(e):
        if str(e.widget).startswith(str(right)) and editor.winfo_height()>area.winfo_height():
            area.yview_scroll(-1 if e.delta>0 else 1,'units')
    root.bind('<MouseWheel>',wheel,add='+')
    app.title=ttk.Label(editor,style='Title.TLabel');app.title.pack(anchor='w',pady=(0,9))
    app.levels14=levels;app.setup14(editor)
    app.label=tk.StringVar()
    ttk.Label(editor,text='Своя подпись',style='Muted.TLabel').pack(anchor='w',pady=(8,3))
    ttk.Entry(editor,textvariable=app.label).pack(fill='x')
    line=ttk.Frame(editor);line.pack(fill='x',pady=(12,5))
    ttk.Label(line,text='Цвет подсветки').pack(side='left')
    app.preview=ttk.Label(line,style='Muted.TLabel');app.preview.pack(side='right')
    pal=ttk.Frame(editor);pal.pack()
    app.swatches=[];app.color_var=tk.IntVar()
    for i,col in enumerate(colors):
        b=tk.Canvas(pal,width=18,height=16,highlightthickness=0,bd=0,bg='#'+col,cursor='hand2')
        b.grid(row=i//16,column=i%16,padx=1,pady=1)
        b.bind('<Button-1>',lambda e,i=i:app.color(i));app.swatches.append(b)
    app.level=tk.StringVar();app.active_level=tk.StringVar()
    line=ttk.Frame(editor);line.pack(fill='x',pady=(12,6))
    for k,(label,v) in enumerate([('Сцена выключена',app.level),('Сцена включена',app.active_level)]):
        line.columnconfigure(k,weight=1,uniform='level')
        ttk.Label(line,text=label,style='Muted.TLabel').grid(row=0,column=k,sticky='w')
        ttk.Combobox(line,textvariable=v,values=[str(x)+'%' for x in levels],width=9,state='readonly').grid(row=1,column=k,sticky='ew',padx=(0,5),pady=4)
    app.managed=tk.BooleanVar()
    ttk.Checkbutton(editor,text='Фиксировать цвет в MIDI-мосте',variable=app.managed).pack(anchor='w')
    ttk.Button(editor,text='Сохранить настройки панели',style='Primary.TButton',command=lambda:app.safe(app.store)).pack(fill='x',pady=(10,5))
    ttk.Button(editor,text='Проверить LED без запуска сцены',command=lambda:app.safe(app.test)).pack(fill='x')
    row=ttk.Frame(editor);row.pack(fill='x',pady=(10,0))
    for title,fn in [('Сбросить выбранные',app.delete_pad),('Сбросить все 64',app.reset_pads)]:
        ttk.Button(row,text=title,style='Danger.TButton',command=lambda fn=fn:app.safe(fn)).pack(side='left',expand=True)
