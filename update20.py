"""GitHub Releases update checker. No credentials; installation is explicit."""
import json, re, sys, threading, urllib.request, urllib.parse, webbrowser, hashlib, tempfile, subprocess, os
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
VERSION='2.0.0'
def version(s):
    m=re.fullmatch(r'v?(\d+)\.(\d+)(?:\.(\d+))?',s)
    if not m:raise ValueError('Неподдерживаемый тег версии')
    return tuple(int(x or 0) for x in m.groups())
def release(repo):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):raise ValueError('Укажите owner/repository')
    req=urllib.request.Request('https://api.github.com/repos/'+repo+'/releases/latest',headers={'User-Agent':'APC-Lighting-Manager','Accept':'application/vnd.github+json'})
    with urllib.request.urlopen(req,timeout=12) as r:d=json.load(r)
    asset=next((a for a in d.get('assets',[]) if a['name']=='APC_Lighting_Manager.exe'),None)
    return d['tag_name'], 'https://github.com/'+repo+'/releases/tag/'+urllib.parse.quote(d['tag_name'],safe=''),asset
class UpdateMixin:
    def setup_updates(self,menu):
        self.d.setdefault('github_repo','ToxaSM/APC-Lighting-Manager')
        if not self.d['github_repo']:self.d['github_repo']='ToxaSM/APC-Lighting-Manager'
        self.d.setdefault('auto_updates',True);self.update_result=None;self.update_busy=False
        m=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Обновления',menu=m);m.add_command(label='Настройки GitHub…',command=self.update_settings);m.add_command(label='Проверить обновления',command=lambda:self.check_update(False));self.root.after(500,self.update_poll)
        if self.d['auto_updates'] and self.d['github_repo']:self.root.after(3000,lambda:self.check_update(True))
    def update_settings(self):
        w=tk.Toplevel(self.root);w.title('GitHub Releases');v=tk.StringVar(value=self.d['github_repo']);a=tk.BooleanVar(value=self.d['auto_updates']);ttk.Label(w,text='Публичный репозиторий owner/repository').pack();ttk.Entry(w,textvariable=v,width=48).pack();ttk.Checkbutton(w,text='Проверять при запуске',variable=a).pack()
        def save():
            if v.get() and not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',v.get()):raise ValueError('Неверное имя репозитория')
            self.d.update(github_repo=v.get(),auto_updates=a.get());self.store();w.destroy()
        ttk.Button(w,text='Сохранить',command=lambda:self.safe(save)).pack()
    def check_update(self,silent):
        if self.update_busy:return
        repo=self.d['github_repo']
        if not repo:
            if not silent:self.update_settings()
            return
        self.update_busy=True
        def worker():
            try:self.update_result=(silent,release(repo),None)
            except Exception as e:self.update_result=(silent,None,str(e))
        threading.Thread(target=worker,daemon=True).start()
    def update_poll(self):
        if self.update_result:
            silent,result,error=self.update_result;self.update_result=None;self.update_busy=False
            if error:
                self.status.set('GitHub: '+error)
                if not silent:messagebox.showerror('GitHub',error)
            else:
                tag,url,asset=result
                try:new=version(tag)>version(VERSION)
                except ValueError:new=False
                if new:
                    self.status.set('Доступно обновление '+tag)
                    import psutil
                    names={self.d.get('process','Pro2.exe').casefold()}
                    from pathlib import Path
                    names.add(Path(self.vars['exe'].get()).name.casefold())
                    if not any((p.info.get('name') or '').casefold() in names for p in psutil.process_iter(['name'])):
                        if getattr(sys,'frozen',False) and asset and re.fullmatch(r'sha256:[a-f0-9]{64}',asset.get('digest') or ''):
                            if messagebox.askyesno('Обновление',f'Скачать и установить {tag}? Программа закроется после проверки SHA-256.'):self.download20(asset)
                        elif messagebox.askyesno('Обновление',f'Доступна версия {tag}. Открыть официальный релиз для скачивания?'):webbrowser.open(url)
                elif not silent:messagebox.showinfo('Обновление','Нет новой стабильной версии')
        self.root.after(500,self.update_poll)

    def download20(self,asset):
        if self.update_busy:return
        self.update_busy=True; self.download_result=None
        def worker():
            target=None
            try:
                url=asset['browser_download_url']; u=urllib.parse.urlparse(url)
                if u.scheme!='https' or u.netloc!='github.com' or not u.path.startswith('/'+self.d['github_repo']+'/releases/download/'):raise ValueError('Недоверенный URL')
                fd,name=tempfile.mkstemp(suffix='.exe');os.close(fd);target=Path(name);h=hashlib.sha256();size=0
                with urllib.request.urlopen(url,timeout=30) as r,target.open('wb') as f:
                    while True:
                        b=r.read(1024*1024)
                        if not b:break
                        size+=len(b)
                        if size>300*1024*1024:raise ValueError('Слишком большой файл')
                        h.update(b);f.write(b)
                if h.hexdigest()!=asset['digest'][7:]:raise ValueError('SHA-256 не совпадает')
                self.download_result=(target,None)
            except Exception as e:
                if target:target.unlink(missing_ok=True)
                self.download_result=(None,str(e))
        threading.Thread(target=worker,daemon=True).start();self.root.after(500,self.install_poll20)
    def install_poll20(self):
        if not self.download_result:self.root.after(500,self.install_poll20);return
        self.update_busy=False;target,error=self.download_result
        if error:messagebox.showerror('Обновление',error);return
        import psutil
        names={self.d.get('process','Pro2.exe').casefold(),Path(self.vars['exe'].get()).name.casefold()}
        if any((p.info.get('name') or '').casefold() in names for p in psutil.process_iter(['name'])) or (self.doc and self.doc['dirty']):
            target.unlink(missing_ok=True);messagebox.showwarning('Обновление','Закройте PRO DMX и сохраните CQ5 перед обновлением');return
        if not messagebox.askyesno('Обновление','Файл проверен. Закрыть менеджер и заменить EXE?'):target.unlink(missing_ok=True);return
        self.store()
        self.stop_bridge()
        if self.bridge and self.bridge.thread.is_alive():target.unlink(missing_ok=True);raise RuntimeError('Мост не остановился')
        env=dict(os.environ,APC_UPDATE_NEW=str(target),APC_UPDATE_EXE=sys.executable,APC_UPDATE_PID=str(os.getpid()),APC_UPDATE_PROCESS=self.d.get('process','Pro2.exe'))
        script=r"""$ErrorActionPreference='Stop'; $p=$env:APC_UPDATE_EXE; $n=$env:APC_UPDATE_NEW; $bak=$p+'.bak'; Wait-Process -Id ([int]$env:APC_UPDATE_PID) -ErrorAction SilentlyContinue; if(Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($env:APC_UPDATE_PROCESS)) -ErrorAction SilentlyContinue){exit 2}; try { Copy-Item -LiteralPath $p -Destination $bak -Force; Copy-Item -LiteralPath $n -Destination $p -Force; Start-Process -FilePath $p; Remove-Item -LiteralPath $n -Force } catch { if(Test-Path -LiteralPath $bak){Copy-Item -LiteralPath $bak -Destination $p -Force}; throw }"""
        subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],env=env)
        if self.remote:self.remote.shutdown();self.remote.server_close()
        if self.tray:self.tray.stop()
        self.root.destroy()
