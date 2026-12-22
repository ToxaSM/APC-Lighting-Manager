"""Small reusable Russian UI hints."""
import tkinter as tk

def tip(widget,text):
    state={'job':None,'window':None}
    def hide(event=None):
        if state['job']:
            widget.after_cancel(state['job']);state['job']=None
        if state['window']:
            state['window'].destroy();state['window']=None
    def show():
        state['job']=None
        if not widget.winfo_exists():return
        w=state['window']=tk.Toplevel(widget);w.wm_overrideredirect(True)
        w.wm_geometry(f'+{widget.winfo_rootx()+12}+{widget.winfo_rooty()+widget.winfo_height()+5}')
        tk.Label(w,text=text,justify='left',background='#fff5cf',foreground='#202020',relief='solid',borderwidth=1,padx=6,pady=4,wraplength=330).pack()
    def enter(event):
        hide();state['job']=widget.after(550,show)
    widget.bind('<Enter>',enter,add='+');widget.bind('<Leave>',hide,add='+');widget.bind('<Destroy>',hide,add='+')
