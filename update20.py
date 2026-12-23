"""GitHub Releases update checker. No credentials; installation is explicit."""
import json, re, sys, threading, urllib.request, urllib.parse, webbrowser, hashlib, tempfile, subprocess, os
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
VERSION='2.2.1'

def restart_env():
    # A onefile restart must unpack into its own directory after the old
    # bootloader has removed _MEIPASS. Keep the parent process unchanged.
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('_PYI_') and k.upper()!='_MEIPASS2'}
    env['PYINSTALLER_RESET_ENVIRONMENT']='1'
    return env

UPDATE_SCRIPT=r'''$ErrorActionPreference='Stop'
$p=$env:APC_UPDATE_EXE
$n=$env:APC_UPDATE_NEW
$bak=$p+'.bak'
$tmp=$p+'.'+[guid]::NewGuid().ToString('N')+'.tmp'
$installed=$false
try {
    Wait-Process -Id ([int]$env:APC_UPDATE_PID) -ErrorAction SilentlyContinue
    [IO.File]::Copy($n,$tmp)
    $algo=[System.Security.Cryptography.SHA256]::Create()
    try { $hash=[BitConverter]::ToString($algo.ComputeHash([IO.File]::ReadAllBytes($tmp))).Replace('-','') }
    finally { $algo.Dispose() }
    if ($hash -ne $env:APC_UPDATE_HASH) { throw 'SHA-256 mismatch' }
    # The outer PyInstaller process can still have the executable locked.
    for ($i=0; $i -lt 60; $i++) {
        if (Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($env:APC_UPDATE_PROCESS)) -ErrorAction SilentlyContinue) { throw 'PRO DMX is running' }
        try {
            [IO.File]::Replace($tmp,$p,$bak)
            $installed=$true
            break
        } catch {
            if ($i -eq 59 -or !(Test-Path -LiteralPath $tmp)) { throw }
            Start-Sleep -Milliseconds 250
        }
    }
    $env:PYINSTALLER_RESET_ENVIRONMENT='1'
    $test=Start-Process -FilePath $p -WorkingDirectory ([IO.Path]::GetDirectoryName($p)) -ArgumentList '--self-test' -PassThru -Wait
    if ($test.ExitCode -ne 0) { throw 'EXE self-test failed' }
    Start-Process -FilePath $p -WorkingDirectory ([IO.Path]::GetDirectoryName($p))
} catch {
    $msg=$_.Exception.Message
    if ($installed -and (Test-Path -LiteralPath $bak)) {
        try { [IO.File]::Copy($bak,$p,$true) } catch { $msg+=' / '+$_.Exception.Message }
    }
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($msg,'APC Lighting Manager')
    exit 1
} finally {
    Remove-Item -LiteralPath $tmp,$n -Force -ErrorAction SilentlyContinue
}
'''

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
        menu.add_command(label='Обновления…',command=self.update_window21)
        self.root.after(500,self.update_poll)
        if self.d['auto_updates'] and self.d['github_repo']:self.root.after(3000,lambda:self.check_update(True))
    def update_window21(self):
        if getattr(self,'update_window',None) and self.update_window.winfo_exists():
            self.update_window.lift();return
        w=self.update_window=tk.Toplevel(self.root);w.title('Обновления APC Lighting Manager');w.geometry('510x310');w.transient(self.root)
        outer=ttk.Frame(w,padding=16);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Установленная версия: '+VERSION,font=('Segoe UI',13,'bold')).pack(anchor='w')
        status=self.update_status21=tk.StringVar(value='Проверка ещё не выполнена')
        ttk.Label(outer,textvariable=status,wraplength=460).pack(anchor='w',pady=8)
        v=tk.StringVar(value=self.d['github_repo']);a=tk.BooleanVar(value=self.d['auto_updates'])
        ttk.Label(outer,text='Репозиторий GitHub (владелец/название)').pack(anchor='w')
        ttk.Entry(outer,textvariable=v).pack(fill='x',pady=4)
        ttk.Checkbutton(outer,text='Проверять новые версии при запуске',variable=a).pack(anchor='w')
        def save():
            if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',v.get()):raise ValueError('Неверное имя репозитория')
            self.d.update(github_repo=v.get(),auto_updates=a.get());self.store();status.set('Настройки сохранены')
        def check():
            save();self.check_update(False)
        ttk.Button(outer,text='Проверить обновления',command=lambda:self.safe(check)).pack(fill='x',pady=(10,3))
        ttk.Button(outer,text='Сохранить настройки',command=lambda:self.safe(save)).pack(fill='x')
        ttk.Button(outer,text='Открыть страницу релизов',command=lambda:webbrowser.open('https://github.com/'+self.d['github_repo']+'/releases')).pack(fill='x',pady=3)
    def update_settings(self):self.update_window21()
    def update_text21(self,text):
        if getattr(self,'update_window',None) and self.update_window.winfo_exists():self.update_status21.set(text)
    def check_update(self,silent):
        if self.update_busy:return
        repo=self.d['github_repo']
        if not repo:
            if not silent:self.update_settings()
            return
        self.update_busy=True;self.update_text21('Проверяю GitHub…')
        def worker():
            try:self.update_result=(silent,release(repo),None)
            except Exception as e:self.update_result=(silent,None,str(e))
        threading.Thread(target=worker,daemon=True).start()
    def update_poll(self):
        if self.update_result:
            silent,result,error=self.update_result;self.update_result=None;self.update_busy=False
            if error:
                self.status.set('GitHub: '+error);self.update_text21('Ошибка: '+error)
                if not silent:messagebox.showerror('GitHub',error)
            else:
                tag,url,asset=result
                try:new=version(tag)>version(VERSION)
                except ValueError:new=False
                if new:
                    self.status.set('Доступно обновление '+tag);self.update_text21('Доступна версия '+tag)
                    import psutil
                    names={self.d.get('process','Pro2.exe').casefold()}
                    from pathlib import Path
                    names.add(Path(self.vars['exe'].get()).name.casefold())
                    if not any((p.info.get('name') or '').casefold() in names for p in psutil.process_iter(['name'])):
                        if getattr(sys,'frozen',False) and asset and re.fullmatch(r'sha256:[a-f0-9]{64}',asset.get('digest') or ''):
                            if messagebox.askyesno('Обновление',f'Скачать и установить {tag}? Программа закроется после проверки SHA-256.'):self.download20(asset)
                        elif messagebox.askyesno('Обновление',f'Доступна версия {tag}. Открыть официальный релиз для скачивания?'):webbrowser.open(url)
                else:
                    self.update_text21('Установлена последняя стабильная версия: '+tag)
                    if not silent and not (getattr(self,'update_window',None) and self.update_window.winfo_exists()):messagebox.showinfo('Обновление','Нет новой стабильной версии')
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
                self.update_hash=h.hexdigest()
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
        env=dict(restart_env(),APC_UPDATE_NEW=str(target),APC_UPDATE_EXE=sys.executable,
                 APC_UPDATE_PID=str(os.getpid()),APC_UPDATE_PROCESS=self.d.get('process','Pro2.exe'),
                 APC_UPDATE_HASH=self.update_hash)
        try:
            subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-Command',UPDATE_SCRIPT],
                             env=env,cwd=str(Path(sys.executable).parent),creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as exc:
            target.unlink(missing_ok=True)
            messagebox.showerror('Обновление',str(exc))
            return
        if self.remote:self.remote.shutdown();self.remote.server_close()
        if self.tray:self.tray.stop()
        self.root.destroy()
