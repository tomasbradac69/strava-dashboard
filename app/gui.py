"""Click-to-run workflow; all processing and image selection stays local."""
from datetime import datetime
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import webbrowser
from PIL import Image,ImageTk
from builder import build_export,load_output,set_hero


class PhotoPicker:
    PAGE_SIZE=24
    def __init__(self,parent,folder):
        self.folder=Path(folder).resolve()
        self.data=load_output(self.folder)
        self.items=[dict(photo,activityId=a['id'],name=a['name'],date=a['date'],sport=a['sport']) for a in self.data['activities'] for photo in a.get('photos',[])]
        self.selected={p['src']:p for p in self.data.get('heroPhotos',[])}
        self.page=0;self.images=[]
        self.window=tk.Toplevel(parent);self.window.title('Vyberte nejvýše tři úvodní fotografie')
        self.window.geometry('940x760');self.window.transient(parent)
        top=ttk.Frame(self.window,padding=12);top.pack(fill='x')
        ttk.Label(top,text='Prohlédněte náhledy a vyberte vlastní úvodní fotky. Nic se neodesílá.').pack(anchor='w')
        self.query=tk.StringVar();entry=ttk.Entry(top,textvariable=self.query);entry.pack(fill='x',pady=8)
        entry.insert(0,'');entry.bind('<KeyRelease>',self.filter_changed)
        ttk.Label(top,text='Hledání podle názvu aktivity, data nebo sportu.').pack(anchor='w')
        self.count=ttk.Label(top);self.count.pack(anchor='w',pady=5)
        outer=ttk.Frame(self.window);outer.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(outer,highlightthickness=0)
        scroll=ttk.Scrollbar(outer,orient='vertical',command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.canvas.pack(side='left',fill='both',expand=True)
        self.grid=ttk.Frame(self.canvas,padding=8);self.canvas.create_window((0,0),window=self.grid,anchor='nw')
        self.grid.bind('<Configure>',lambda _:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        bottom=ttk.Frame(self.window,padding=12);bottom.pack(fill='x')
        ttk.Button(bottom,text='← Předchozí',command=lambda:self.move(-1)).pack(side='left')
        ttk.Button(bottom,text='Další →',command=lambda:self.move(1)).pack(side='left',padx=8)
        ttk.Button(bottom,text='Uložit výběr',command=self.save).pack(side='right')
        ttk.Button(bottom,text='Zrušit',command=self.window.destroy).pack(side='right',padx=8)
        self.render()

    def filtered(self):
        q=self.query.get().strip().casefold()
        return [p for p in self.items if q in (p['name']+' '+p['date']+' '+p['sport']).casefold()]

    def filter_changed(self,event=None):
        self.page=0;self.render()

    def move(self,delta):
        pages=max(1,(len(self.filtered())+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        self.page=max(0,min(pages-1,self.page+delta));self.render()

    def toggle(self,item,checked):
        if checked.get():
            if len(self.selected)>=3:
                checked.set(False);messagebox.showinfo('Výběr','Lze vybrat nejvýše tři fotografie.',parent=self.window);return
            self.selected[item['src']]=item
        else:self.selected.pop(item['src'],None)
        self.update_count()

    def update_count(self):
        total=len(self.filtered());pages=max(1,(total+self.PAGE_SIZE-1)//self.PAGE_SIZE)
        self.count.configure(text=f'Vybráno {len(self.selected)} / 3 · {total} fotografií ve filtru · strana {self.page+1} / {pages}')

    def render(self):
        for child in self.grid.winfo_children():child.destroy()
        self.images=[]
        items=self.filtered()[self.page*self.PAGE_SIZE:(self.page+1)*self.PAGE_SIZE]
        for index,item in enumerate(items):
            card=ttk.Frame(self.grid,padding=8);card.grid(row=index//4,column=index%4,sticky='n')
            path=(self.folder/item.get('thumb',item['src'])).resolve()
            try:
                if not path.is_relative_to(self.folder/'assets'):raise ValueError('Unsafe photo path')
                with Image.open(path) as original:
                    image=original.copy();image.thumbnail((195,125))
                photo=ImageTk.PhotoImage(image);self.images.append(photo)
                ttk.Label(card,image=photo).pack()
            except (OSError,ValueError):ttk.Label(card,text='Náhled není dostupný',width=25).pack()
            checked=tk.BooleanVar(value=item['src'] in self.selected)
            ttk.Checkbutton(card,text=item['date']+'\n'+item['name'][:42],variable=checked,command=lambda p=item,v=checked:self.toggle(p,v)).pack(anchor='w',pady=5)
        self.update_count();self.canvas.yview_moveto(0)

    def save(self):
        try:set_hero(self.folder,[{'activityId':p['activityId'],'src':p['src']} for p in self.selected.values()])
        except (OSError,ValueError) as exc:messagebox.showerror('Nelze uložit',str(exc),parent=self.window);return
        self.window.destroy()
        messagebox.showinfo('Uloženo','Úvodní fotografie byly uložené. V otevřeném prohlížeči stránku obnovte.')


class Application:
    def __init__(self,root):
        self.root=root;self.busy=False;self.current_output=None;self.events=queue.Queue()
        root.title('Strava · lokální sportovní přehled');root.geometry('800x560');root.minsize(650,480)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.source=tk.StringVar();self.output=tk.StringVar(value=str(Path(__file__).resolve().parents[1]/'output'/('prehled-'+datetime.now().strftime('%Y%m%d-%H%M%S'))));self.name=tk.StringVar()
        frame=ttk.Frame(root,padding=20);frame.pack(fill='both',expand=True);frame.columnconfigure(0,weight=1)
        ttk.Label(frame,text='Strava → soukromý sportovní přehled',font=('Segoe UI',18,'bold')).grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,8))
        ttk.Label(frame,text='Český nebo anglický export účtu. ZIP zůstane beze změny.').grid(row=1,column=0,columnspan=2,sticky='w')
        ttk.Label(frame,text='Stažený ZIP ze Stravy').grid(row=2,column=0,sticky='w',pady=(18,4))
        ttk.Entry(frame,textvariable=self.source).grid(row=3,column=0,sticky='ew')
        ttk.Button(frame,text='Vybrat ZIP…',command=self.choose_source).grid(row=3,column=1,padx=(8,0))
        ttk.Label(frame,text='Nová výstupní složka (nesmí již existovat)').grid(row=4,column=0,sticky='w',pady=(12,4))
        ttk.Entry(frame,textvariable=self.output).grid(row=5,column=0,sticky='ew')
        ttk.Button(frame,text='Kam uložit…',command=self.choose_output).grid(row=5,column=1,padx=(8,0))
        ttk.Label(frame,text='Jméno v záhlaví – prázdné pole použije první jméno z profilu').grid(row=6,column=0,columnspan=2,sticky='w',pady=(12,4))
        ttk.Entry(frame,textvariable=self.name).grid(row=7,column=0,sticky='ew')
        self.build_button=ttk.Button(frame,text='Vytvořit přehled',command=self.start);self.build_button.grid(row=8,column=0,sticky='w',pady=16)
        self.progress=ttk.Progressbar(frame,mode='indeterminate');self.progress.grid(row=9,column=0,columnspan=2,sticky='ew')
        self.status=ttk.Label(frame,text='Připraveno. U velkého archivu může zpracování trvat několik minut.',wraplength=730);self.status.grid(row=10,column=0,columnspan=2,sticky='w',pady=10)
        actions=ttk.Frame(frame);actions.grid(row=11,column=0,columnspan=2,sticky='w',pady=8)
        self.open_button=ttk.Button(actions,text='Otevřít přehled',command=self.open_dashboard,state='disabled');self.open_button.pack(side='left')
        self.photos_button=ttk.Button(actions,text='Vybrat úvodní fotky…',command=self.pick_photos,state='disabled');self.photos_button.pack(side='left',padx=8)
        ttk.Button(actions,text='Načíst hotový přehled…',command=self.load_existing).pack(side='left')
        ttk.Label(frame,text='Žádné přihlášení ani nahrávání dat. Mapový podklad se připojí jen na vyžádání.',wraplength=730).grid(row=12,column=0,columnspan=2,sticky='w',pady=12)
        root.after(100,self.poll)

    def choose_source(self):
        path=filedialog.askopenfilename(title='Strava export',filetypes=[('ZIP archiv','*.zip')])
        if path:self.source.set(path)

    def choose_output(self):
        path=filedialog.askdirectory(title='Vyberte nadřazenou složku pro nový přehled')
        if path:self.output.set(str(Path(path)/('prehled-'+datetime.now().strftime('%Y%m%d-%H%M%S'))))

    def start(self):
        if self.busy:return
        if not self.source.get() or not self.output.get():messagebox.showerror('Chybí výběr','Vyberte ZIP a novou výstupní složku.');return
        source,output,name=self.source.get(),self.output.get(),self.name.get().strip() or None
        self.busy=True;self.build_button.configure(state='disabled');self.progress.start()
        def work():
            try:
                result=build_export(source,output,name,lambda text:self.events.put(('progress',text)))
                self.events.put(('done',str(result.parent)))
            except Exception as exc:self.events.put(('error',str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def poll(self):
        try:
            while True:
                kind,message=self.events.get_nowait();self.status.configure(text=message)
                if kind in ('done','error'):
                    self.busy=False;self.progress.stop();self.build_button.configure(state='normal')
                    if kind=='done':self.activate(Path(message));self.status.configure(text='Hotovo. Otevřete přehled nebo vyberte úvodní fotografie.')
                    else:messagebox.showerror('Zpracování se nezdařilo',message,parent=self.root)
        except queue.Empty:pass
        self.root.after(100,self.poll)

    def activate(self,folder):
        self.current_output=folder;self.open_button.configure(state='normal');self.photos_button.configure(state='normal')

    def open_dashboard(self):
        if self.current_output:webbrowser.open((self.current_output/'Sportovni-prehled.html').as_uri())

    def pick_photos(self):
        if self.current_output:
            try:PhotoPicker(self.root,self.current_output)
            except (ValueError,OSError) as exc:messagebox.showerror('Nelze otevřít fotografie',str(exc),parent=self.root)

    def load_existing(self):
        folder=filedialog.askdirectory(title='Složka hotového přehledu')
        if not folder:return
        try:load_output(folder)
        except (ValueError,OSError) as exc:messagebox.showerror('Neplatný přehled',str(exc),parent=self.root);return
        self.activate(Path(folder));self.status.configure(text='Načteno: '+folder)

    def close(self):
        if self.busy:messagebox.showinfo('Probíhá zpracování','Počkejte prosím na dokončení. Původní ZIP se nemění.',parent=self.root);return
        self.root.destroy()


def main():
    root=tk.Tk();Application(root);root.mainloop()


if __name__=='__main__':main()
