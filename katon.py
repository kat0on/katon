import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import threading, time, json, os, sys, ctypes
from pathlib import Path

try:
    from PIL import Image, ImageTk, ImageDraw
except Exception:
    Image = ImageTk = ImageDraw = None

APP = "Katon"
ROOT = Path(os.getenv("APPDATA", str(Path.home()))) / "Katon"
ROOT.mkdir(parents=True, exist_ok=True)
CONFIG = ROOT / "settings.json"
MACROS = ROOT / "macros.json"

BG="#090914"; PANEL="#151426"; PANEL2="#1d1a35"; PURPLE="#873cff"; PURPLE2="#5b20d5"
WHITE="#f4f1ff"; MUTED="#aaa5c4"; GREEN="#29dc85"

def send_click(button="left"):
    if os.name != "nt":
        return
    flags={"left":0x0002,"right":0x0008,"middle":0x0020}
    up={"left":0x0004,"right":0x0010,"middle":0x0040}
    extra=ctypes.c_ulong(0)
    ii=ctypes.c_ulong(0)
    class MOUSEINPUT(ctypes.Structure):
        _fields_=[("dx",ctypes.c_long),("dy",ctypes.c_long),("mouseData",ctypes.c_ulong),("dwFlags",ctypes.c_ulong),("time",ctypes.c_ulong),("dwExtraInfo",ctypes.POINTER(ctypes.c_ulong))]
    class INPUT(ctypes.Structure):
        class U(ctypes.Union): _fields_=[("mi",MOUSEINPUT)]
        _anonymous_=("u",); _fields_=[("type",ctypes.c_ulong),("u",U)]
    for f in (flags[button],up[button]):
        inp=INPUT(type=0,mi=MOUSEINPUT(0,0,0,f,0,ctypes.pointer(extra)))
        ctypes.windll.user32.SendInput(1,ctypes.byref(inp),ctypes.sizeof(inp))

class Katon:
    def __init__(self, root):
        self.root=root; root.title("Katon"); root.geometry("1120x720"); root.minsize(900,600); root.configure(bg=BG)
        try: root.iconbitmap(default=str(Path(__file__).with_name("assets")/"katon.ico"))
        except: pass
        self.settings=self.load(CONFIG, {"background":"","theme":"Neon"})
        self.macros=self.load(MACROS, [])
        self.running=False; self.stop_event=threading.Event(); self.bg_photo=None; self.macro_photos=[]
        self.style=ttk.Style(); self.style.theme_use("clam")
        self.style.configure("TCombobox",fieldbackground=PANEL2,background=PANEL2,foreground=WHITE)
        self.build()
        self.apply_background()
        self.content.bind("<Configure>", lambda e: self.resize_background())
        self.root.protocol("WM_DELETE_WINDOW",self.close)

    def load(self,p,default):
        try: return json.loads(p.read_text(encoding="utf-8"))
        except: return default
    def save(self):
        CONFIG.write_text(json.dumps(self.settings,indent=2),encoding="utf-8")
        MACROS.write_text(json.dumps(self.macros,indent=2),encoding="utf-8")
    def label(self,parent,text,size=11,color=WHITE,bold=False):
        return tk.Label(parent,text=text,bg=parent.cget("bg"),fg=color,font=("Segoe UI",size,"bold" if bold else "normal"))
    def button(self,parent,text,cmd,primary=False):
        b=tk.Button(parent,text=text,command=cmd,bg=PURPLE if primary else PANEL2,fg=WHITE,activebackground=PURPLE2,activeforeground=WHITE,relief="flat",bd=0,font=("Segoe UI",10,"bold"),padx=14,pady=9,cursor="hand2")
        return b
    def panel(self,parent):
        return tk.Frame(parent,bg=PANEL,highlightbackground="#302653",highlightthickness=1)
    def build(self):
        self.shell=tk.Frame(self.root,bg=BG); self.shell.pack(fill="both",expand=True)
        self.sidebar=tk.Frame(self.shell,bg="#0d0d1c",width=190); self.sidebar.pack(side="left",fill="y"); self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar,text="🐱  Katon",bg="#0d0d1c",fg=WHITE,font=("Segoe UI",19,"bold")).pack(pady=(25,30))
        self.content=tk.Frame(self.shell,bg=BG); self.content.pack(side="left",fill="both",expand=True)
        self.nav={}
        for name in ["Home","Auto Clicker","KatonMacro","Profiles","Themes","Settings","About"]:
            self.nav[name]=self.button(self.sidebar,name,lambda n=name:self.show(n))
            self.nav[name].pack(fill="x",padx=13,pady=5)
        self.status=tk.Label(self.root,text="●  Ready to use!                                      Katon v2.1.0",bg="#101020",fg=GREEN,anchor="w",padx=18,pady=9)
        self.status.pack(side="bottom",fill="x")
        self.show("Home")
    def apply_background(self):
        self.bg_label = tk.Label(self.content, bg=BG, bd=0)
        self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)
        self.bg_label.lower()
        self.resize_background()
    def resize_background(self):
        path = self.settings.get("background", "")
        if not path or not Image:
            self.bg_label.configure(image="", bg=BG)
            self.bg_photo = None
            return
        try:
            w=max(1,self.content.winfo_width()); h=max(1,self.content.winfo_height())
            im=Image.open(path).convert("RGB")
            im.thumbnail((w,h))
            canvas=Image.new("RGB",(w,h),(9,9,20))
            canvas.paste(im,((w-im.width)//2,(h-im.height)//2))
            self.bg_photo=ImageTk.PhotoImage(canvas)
            self.bg_label.configure(image=self.bg_photo)
            self.bg_label.lower()
        except Exception:
            self.bg_label.configure(image="",bg=BG)
    def clear(self):
        for w in self.content.winfo_children():
            if w is not getattr(self, "bg_label", None): w.destroy()
    def heading(self,title,sub=None):
        self.label(self.content,title,24,WHITE,True).pack(anchor="w",padx=25,pady=(22,3))
        if sub:self.label(self.content,sub,10,MUTED).pack(anchor="w",padx=26,pady=(0,14))
    def show(self,name):
        self.clear()
        for n,b in self.nav.items(): b.configure(bg=PURPLE2 if n==name else "#0d0d1c")
        if name=="Home": self.home()
        elif name=="Auto Clicker": self.clicker_page()
        elif name=="KatonMacro": self.macro_page()
        elif name=="Profiles": self.profiles()
        elif name=="Themes": self.themes()
        elif name=="Settings": self.themes()
        else: self.heading("About Katon","A customizable macro and auto-clicking desktop tool.")
    def home(self):
        self.heading("Welcome to Katon","Automate. Customize. Dominate.")
        row=tk.Frame(self.content,bg=BG); row.pack(fill="x",padx=22,pady=8)
        for name,desc in [("Auto Clicker","Click exactly how you want"),("KatonMacro","Create powerful macros"),("Profiles","Save your setups"),("Themes","Make it yours")]:
            p=self.panel(row); p.pack(side="left",fill="both",expand=True,padx=5)
            self.label(p,name,12,WHITE,True).pack(anchor="w",padx=14,pady=(15,3))
            self.label(p,desc,9,MUTED).pack(anchor="w",padx=14,pady=(0,15))
            p.bind("<Button-1>",lambda e,n=name:self.show(n))
        mid=tk.Frame(self.content,bg=BG); mid.pack(fill="both",expand=True,padx=22,pady=12)
        left=self.panel(mid); left.pack(side="left",fill="both",expand=True,padx=(0,8))
        top=tk.Frame(left,bg=PANEL);top.pack(fill="x",padx=14,pady=12)
        self.label(top,"Your Macros",15,WHITE,True).pack(side="left")
        self.button(top,"+ New Macro",self.add_macro,True).pack(side="right")
        self.render_macros(left,compact=True)
        right=self.panel(mid);right.pack(side="left",fill="both",expand=True,padx=(8,0))
        self.label(right,"Auto Clicker",15,WHITE,True).pack(anchor="w",padx=16,pady=15)
        self.label(right,"Choose your click settings and start.",10,MUTED).pack(anchor="w",padx=16)
        self.button(right,"Open Auto Clicker",lambda:self.show("Auto Clicker"),True).pack(fill="x",padx=16,pady=18)
        self.label(right,"Up to 1,000 CPS*  •  Emergency stop: F6",9,MUTED).pack(anchor="w",padx=16,pady=5)
    def clicker_page(self):
        self.heading("Auto Clicker","Configure click type, speed and activation.")
        p=self.panel(self.content);p.pack(anchor="nw",fill="x",padx=25,pady=10)
        self.click_type=tk.StringVar(value="left");self.mode=tk.StringVar(value="Toggle");self.location=tk.StringVar(value="Follow Mouse")
        self.cps=tk.IntVar(value=100)
        self.option(p,"Click Type",self.click_type,["left","right","middle"])
        self.option(p,"Mode",self.mode,["Toggle","Hold"])
        self.option(p,"Click Location",self.location,["Follow Mouse","Fixed Spot"])
        line=tk.Frame(p,bg=PANEL);line.pack(fill="x",padx=18,pady=10)
        self.label(line,"Clicks per second (1–1000)",11).pack(side="left")
        tk.Spinbox(line,from_=1,to=1000,textvariable=self.cps,width=8,bg=PANEL2,fg=WHITE,insertbackground=WHITE,buttonbackground=PANEL2,relief="flat").pack(side="right")
        self.click_btn=self.button(p,"▶  Start",self.toggle_clicker,True);self.click_btn.pack(fill="x",padx=18,pady=(15,18))
        self.label(self.content,"F6 is the emergency stop hotkey while the app is running.",10,MUTED).pack(anchor="w",padx=27,pady=5)
        self.root.bind_all("<F6>",lambda e:self.stop_clicker())
    def option(self,parent,title,var,values):
        line=tk.Frame(parent,bg=PANEL);line.pack(fill="x",padx=18,pady=9)
        self.label(line,title,11).pack(side="left")
        box=ttk.Combobox(line,textvariable=var,values=values,state="readonly",width=18);box.pack(side="right")
    def toggle_clicker(self):
        if self.running:self.stop_clicker();return
        try: cps=max(1,min(1000,int(self.cps.get())))
        except: cps=100
        self.running=True;self.stop_event.clear();self.click_btn.configure(text="■  Stop",bg="#bd315e")
        threading.Thread(target=self.click_loop,args=(cps,self.click_type.get()),daemon=True).start()
        self.status.configure(text="●  Auto Clicker running  •  Press F6 to stop",fg=GREEN)
    def click_loop(self,cps,button):
        delay=1/max(1,cps)
        while not self.stop_event.is_set():
            t=time.perf_counter();send_click(button);self.stop_event.wait(max(0,delay-(time.perf_counter()-t)))
    def stop_clicker(self):
        self.stop_event.set();self.running=False
        if hasattr(self,"click_btn"):
            try:self.click_btn.configure(text="▶  Start",bg=PURPLE)
            except:pass
        self.status.configure(text="●  Ready to use!",fg=GREEN)
    def macro_page(self):
        self.heading("KatonMacro","Create and manage custom macro sequences.")
        bar=tk.Frame(self.content,bg=BG);bar.pack(fill="x",padx=25)
        self.button(bar,"+ New Macro",self.add_macro,True).pack(side="right")
        p=self.panel(self.content);p.pack(fill="both",expand=True,padx=25,pady=12)
        self.render_macros(p,compact=False)
    def render_macros(self,parent,compact=False):
        holder=tk.Frame(parent,bg=PANEL);holder.pack(fill="both",expand=True,padx=10,pady=5)
        self.macro_photos=[]
        if not self.macros:
            self.label(holder,"No macros yet. Create your first macro.",11,MUTED).pack(pady=25);return
        for i,m in enumerate(self.macros):
            row=tk.Frame(holder,bg="#1a1830",highlightbackground="#302653",highlightthickness=1);row.pack(fill="x",pady=4)
            thumb=tk.Label(row,text="🐱",bg="#282044",fg=WHITE,width=7,height=3,font=("Segoe UI",16));thumb.pack(side="left",padx=8,pady=7)
            if Image and m.get("image") and os.path.exists(m["image"]):
                try:
                    im=Image.open(m["image"]);im.thumbnail((76,58)); ph=ImageTk.PhotoImage(im);self.macro_photos.append(ph);thumb.configure(image=ph,text="")
                except:pass
            info=tk.Frame(row,bg="#1a1830");info.pack(side="left",fill="both",expand=True,pady=10)
            self.label(info,m.get("name","Untitled Macro"),11,WHITE,True).pack(anchor="w")
            self.label(info,m.get("summary","No actions"),9,MUTED).pack(anchor="w")
            self.button(row,"Run",lambda idx=i:self.run_macro(idx),True).pack(side="right",padx=5)
            self.button(row,"Edit",lambda idx=i:self.edit_macro(idx)).pack(side="right",padx=5)
            self.button(row,"✕",lambda idx=i:self.delete_macro(idx)).pack(side="right",padx=5)
    def add_macro(self):
        self.edit_dialog(None)
    def edit_macro(self,i):
        self.edit_dialog(i)
    def edit_dialog(self,i):
        old=self.macros[i].copy() if i is not None else {"name":"New Macro","image":"","summary":"Click • Wait • Key","steps":[{"type":"click","button":"left","count":1,"delay":0.1}]}
        win=tk.Toplevel(self.root);win.title("Macro Editor");win.configure(bg=BG);win.geometry("470x440");win.transient(self.root)
        self.label(win,"Macro name",11).pack(anchor="w",padx=18,pady=(18,3))
        name=tk.Entry(win,bg=PANEL2,fg=WHITE,insertbackground=WHITE,relief="flat");name.pack(fill="x",padx=18,pady=5);name.insert(0,old["name"])
        self.label(win,"Image for this macro (optional)",11).pack(anchor="w",padx=18,pady=(12,3))
        img=tk.StringVar(value=old.get("image",""))
        def pick():
            f=filedialog.askopenfilename(filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp")])
            if f:img.set(f);img_lbl.configure(text=Path(f).name)
        self.button(win,"Choose image…",pick).pack(anchor="w",padx=18,pady=4)
        img_lbl=self.label(win,Path(img.get()).name if img.get() else "No image selected",9,MUTED);img_lbl.pack(anchor="w",padx=20)
        self.label(win,"Actions",11).pack(anchor="w",padx=18,pady=(12,3))
        action=tk.StringVar(value=old.get("steps",[{"type":"click"}])[0].get("type","click"))
        ttk.Combobox(win,textvariable=action,values=["click","key","wait"],state="readonly").pack(anchor="w",padx=18)
        self.label(win,"Count / key / wait seconds",9,MUTED).pack(anchor="w",padx=18,pady=(8,2))
        val=tk.Entry(win,bg=PANEL2,fg=WHITE,insertbackground=WHITE,relief="flat");val.pack(fill="x",padx=18);val.insert(0,"1" if action.get()=="click" else ("e" if action.get()=="key" else "0.2"))
        self.label(win,"This first version supports one action per macro.",9,MUTED).pack(anchor="w",padx=18,pady=8)
        def save():
            typ=action.get()
            try:
                v=val.get().strip()
                step={"type":typ}
                if typ=="click":step.update(button="left",count=max(1,min(10000,int(v))),delay=.1)
                elif typ=="key":step.update(key=v[:1].lower())
                else:step.update(seconds=max(0,min(60,float(v))))
                obj={"name":name.get().strip() or "Untitled Macro","image":img.get(),"summary":typ+" • "+v,"steps":[step]}
                if i is None:self.macros.append(obj)
                else:self.macros[i]=obj
                self.save();win.destroy();self.show("KatonMacro")
            except Exception as e:messagebox.showerror("Invalid value",str(e))
        self.button(win,"Save Macro",save,True).pack(fill="x",padx=18,pady=16)
    def run_macro(self,i):
        m=self.macros[i]
        def work():
            for s in m.get("steps",[]):
                if s["type"]=="wait":time.sleep(s.get("seconds",.2))
                elif s["type"]=="click":
                    for _ in range(min(10000,s.get("count",1))):send_click(s.get("button","left"));time.sleep(s.get("delay",.1))
                elif s["type"]=="key" and os.name=="nt":
                    vk=ord(s.get("key","e").upper());ctypes.windll.user32.keybd_event(vk,0,0,0);ctypes.windll.user32.keybd_event(vk,0,2,0)
        threading.Thread(target=work,daemon=True).start()
        self.status.configure(text="●  Running macro: "+m["name"],fg=GREEN)
    def delete_macro(self,i):
        if messagebox.askyesno("Delete macro","Delete this macro?"):
            self.macros.pop(i);self.save();self.show("KatonMacro")
    def themes(self):
        self.heading("Themes & Background","Choose a background image for the entire Katon app.")
        p=self.panel(self.content);p.pack(fill="x",padx=25,pady=10)
        self.label(p,"App background image",13,WHITE,True).pack(anchor="w",padx=18,pady=(18,5))
        self.label(p,"Your selected image is saved and reused next time.",10,MUTED).pack(anchor="w",padx=18)
        row=tk.Frame(p,bg=PANEL);row.pack(fill="x",padx=18,pady=15)
        self.button(row,"Choose background image…",self.choose_bg,True).pack(side="left")
        self.button(row,"Remove background",self.remove_bg).pack(side="left",padx=8)
        self.label(p,"App icon: cute cat • No login or account required.",10,MUTED).pack(anchor="w",padx=18,pady=(0,18))
    def choose_bg(self):
        f=filedialog.askopenfilename(filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp")])
        if f:self.settings["background"]=f;self.save();self.resize_background();messagebox.showinfo("Saved","Background image applied and saved.")
    def remove_bg(self):
        self.settings["background"]="";self.save();self.resize_background();messagebox.showinfo("Saved","Background removed.")
    def profiles(self):
        self.heading("Profiles","Macro data is saved locally on this PC.")
        p=self.panel(self.content);p.pack(fill="x",padx=25,pady=12)
        self.label(p,"Your macros and preferences are stored in:",10,MUTED).pack(anchor="w",padx=18,pady=(18,5))
        self.label(p,str(ROOT),10,WHITE).pack(anchor="w",padx=18,pady=(0,18))
    def close(self):
        self.stop_clicker();self.save();self.root.destroy()

if __name__=="__main__":
    root=tk.Tk();app=Katon(root);root.mainloop()
