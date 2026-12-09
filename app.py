from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinterdnd2 import DND_FILES, TkinterDnD

from preview import PdfPreview

CERTIFICATE_SUFFIXES = {".p12", ".pfx"}


class PasswordDialog(simpledialog.Dialog):
    def body(self, parent):
        ttk.Label(parent, text="Contraseña de la copia del certificado").pack(anchor="w")
        self.password = ttk.Entry(parent, show="•", width=34)
        self.password.pack(fill="x", pady=(6, 0))
        return self.password

    def buttonbox(self):
        buttons = ttk.Frame(self, padding=(8, 0, 8, 8))
        ttk.Button(buttons, text="Cancelar", command=self.cancel).pack(side="right")
        ttk.Button(buttons, text="Aceptar", command=self.ok, default="active").pack(side="right", padx=(0, 8))
        buttons.pack(fill="x")
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def apply(self):
        self.result = self.password.get()


class ReplacePdfDialog(simpledialog.Dialog):
    def __init__(self, parent, filename):
        self.filename = filename
        super().__init__(parent, "Reemplazar PDF")

    def body(self, parent):
        ttk.Label(parent, text=f"Ya existe «{self.filename}». ¿Quieres reemplazarlo?",
                  wraplength=420).pack(anchor="w", padx=8, pady=8)
        return self

    def buttonbox(self):
        buttons = ttk.Frame(self, padding=(8, 0, 8, 8))
        replace = ttk.Button(buttons, text="Reemplazar", command=self.ok)
        replace.pack(side="right")
        cancel = ttk.Button(buttons, text="Cancelar", command=self.cancel, default="active")
        cancel.pack(side="right", padx=(0, 8))
        buttons.pack(fill="x")
        self.initial_focus = cancel
        cancel.bind("<Return>", self.cancel)
        replace.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def apply(self):
        self.result = True


class SavePdfDialog(simpledialog.Dialog):
    def __init__(self, parent, source):
        self.source = source
        self.directory = source.parent
        super().__init__(parent, "Guardar PDF firmado")

    def body(self, parent):
        self.filename = tk.StringVar(master=self, value=self.source.stem + "-firmado.pdf")
        self.folder = tk.StringVar(master=self, value=str(self.directory))
        ttk.Label(parent, text="Nombre del archivo").pack(anchor="w")
        name = ttk.Entry(parent, textvariable=self.filename, width=48)
        name.pack(fill="x", pady=(4, 8))
        ttk.Label(parent, textvariable=self.folder, wraplength=370).pack(anchor="w")
        ttk.Button(parent, text="Elegir carpeta…", command=self.choose_folder).pack(anchor="w", pady=6)
        self.error = tk.StringVar(master=self)
        ttk.Label(parent, textvariable=self.error, wraplength=370).pack(anchor="w")
        name.selection_range(0, len(self.filename.get()) - 4)
        return name

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Elegir carpeta", initialdir=self.directory,
                                         mustexist=True)
        if folder:
            self.directory = Path(folder)
            self.folder.set(folder)

    def buttonbox(self):
        buttons = ttk.Frame(self, padding=(8, 0, 8, 8))
        ttk.Button(buttons, text="Guardar", command=self.ok, default="active").pack(side="right")
        ttk.Button(buttons, text="Cancelar", command=self.cancel).pack(side="right", padx=(0, 8))
        buttons.pack(fill="x")
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def validate(self):
        name = self.filename.get().strip()
        if not name or name in {".", ".."} or "/" in name or ":" in name or "\x00" in name:
            self.error.set("Escribe un nombre de archivo válido.")
            return False
        self.destination = self.directory / (name if name.lower().endswith(".pdf") else name + ".pdf")
        if self.destination.is_dir():
            self.error.set("Ya existe una carpeta con ese nombre.")
            return False
        return True

    def apply(self):
        self.result = self.destination


class App:
    def __init__(self, window):
        self.window = window
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.source = None
        self.certificate_path = None
        self.mode = tk.StringVar(value="installed")
        self.document = tk.StringVar(value="Ningún documento seleccionado")
        self.status = tk.StringVar()
        self.certificate_label = tk.StringVar(value="Arrastra aquí el certificado .p12 o .pfx.")
        window.title("Firmador de PDF")
        window.geometry("860x730")
        window.minsize(610, 490)
        window.protocol("WM_DELETE_WINDOW", self.close)
        menu = tk.Menu(window)
        help_menu = tk.Menu(menu, name="help", tearoff=False)
        help_menu.add_command(label="Acerca de", command=self.show_about)
        menu.add_cascade(label="Ayuda", menu=help_menu)
        window.config(menu=menu)
        panel = ttk.Frame(window, padding=16)
        panel.pack(fill="both", expand=True)
        header = ttk.Frame(panel)
        header.pack(fill="x", pady=(0, 10))
        self.choose = ttk.Button(header, text="Abrir PDF…", command=self.choose_source)
        self.choose.pack(side="left", padx=(0, 12))
        ttk.Label(header, textvariable=self.document, wraplength=440).pack(side="left")
        self.preview = PdfPreview(panel, self.update_selection)
        self.preview.pack(fill="both", expand=True)
        self.selection = tk.StringVar(value="Dibuja un recuadro sobre el PDF para colocar la firma.")
        ttk.Label(panel, textvariable=self.selection, wraplength=550).pack(anchor="w", pady=(9, 4))
        controls = ttk.Frame(panel)
        controls.pack(fill="x")
        for value, label in (("installed", "Certificado instalado"), ("file", "Archivo .p12 o .pfx")):
            ttk.Radiobutton(controls, text=label, value=value, variable=self.mode,
                            command=self.update_certificate_controls).pack(side="left", padx=(0, 10))
        self.close_button = ttk.Button(controls, text="Cerrar", command=self.close)
        self.close_button.pack(side="right", padx=(8, 0))
        self.button = ttk.Button(controls, text="Firmar y guardar…", command=self.start, state="disabled")
        self.button.pack(side="right")
        self.status_label = ttk.Label(panel, textvariable=self.status, wraplength=550)
        self.status_label.pack(anchor="w", pady=(4, 0))
        self.certificate_row = ttk.Frame(panel)
        self.choose_certificate_button = ttk.Button(
            self.certificate_row, text="Abrir certificado…", command=self.choose_certificate
        )
        self.choose_certificate_button.pack(side="left", padx=(0, 10))
        ttk.Label(self.certificate_row, textvariable=self.certificate_label, wraplength=440).pack(side="left")
        for target in (window, panel, self.preview.canvas, self.certificate_row):
            target.drop_target_register(DND_FILES)
            target.dnd_bind("<<Drop>>", self.drop_source)

    def show_about(self):
        messagebox.showinfo(
            "Acerca de Firmador de PDF",
            "Firmador de PDF\n\nAutor: Juan Luis Palmés Martín\nLicencia: GNU AGPL v3",
            parent=self.window,
        )

    def choose_source(self):
        path = filedialog.askopenfilename(
            parent=self.window, title="Abrir PDF", filetypes=[("Documento PDF", "*.pdf")]
        )
        if path:
            self.open_source(path)

    def drop_source(self, event):
        if self.job is not None or self.window.grab_current() is not None:
            return "refuse_drop"
        paths = self.window.tk.splitlist(event.data)
        if len(paths) != 1:
            self.status.set("Arrastra un solo archivo cada vez.")
            return "refuse_drop"
        path = Path(paths[0])
        if path.suffix.lower() in CERTIFICATE_SUFFIXES:
            if self.mode.get() != "file":
                self.status.set("Selecciona «Archivo .p12 o .pfx» para usar este certificado.")
                return "refuse_drop"
            accepted = self.set_certificate(path)
        else:
            accepted = self.open_source(path)
        return "copy" if accepted else "refuse_drop"

    def update_certificate_controls(self):
        if self.mode.get() == "file":
            self.certificate_row.pack(fill="x", pady=(6, 0), before=self.status_label)
        else:
            self.certificate_row.pack_forget()
        self.choose_certificate_button.config(state="normal" if self.job is None else "disabled")

    def choose_certificate(self):
        path = filedialog.askopenfilename(
            parent=self.window, title="Copia del certificado",
            filetypes=[("Certificado PKCS#12", ("*.p12", "*.pfx"))],
        )
        if path and self.set_certificate(Path(path)):
            return self.certificate_path
        return None

    def set_certificate(self, path):
        if path.suffix.lower() not in CERTIFICATE_SUFFIXES or not path.is_file():
            self.status.set("Selecciona un archivo .p12 o .pfx disponible.")
            return False
        self.certificate_path = path
        self.certificate_label.set(path.name)
        self.status.set("")
        return True

    def open_source(self, path):
        try:
            source = Path(path)
            if source.suffix.lower() != ".pdf":
                raise ValueError("Selecciona un archivo PDF.")
            self.preview.load(source)
            self.source = source
            self.document.set(source.name)
            self.status.set("")
            return True
        except Exception as error:
            messagebox.showerror("No se pudo abrir el PDF", str(error), parent=self.window)
            return False

    def update_selection(self):
        placement = self.preview.placement
        self.selection.set(
            f"Recuadro de firma en la página {placement[0] + 1}." if placement else
            "Dibuja un recuadro sobre el PDF para colocar la firma."
        )
        self.button.config(state="normal" if placement and self.job is None else "disabled")

    def pick_identity(self, entries):
        from certificate_preferences import (
            certificate_fingerprint, preference_path, read_preferred_certificate,
            save_preferred_certificate, visible_certificates,
        )
        from core import certificate_name, signing_exclusion

        dialog = tk.Toplevel(self.window)
        dialog.title("Seleccionar certificado")
        dialog.transient(self.window)
        dialog.grab_set()
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        summary = tk.StringVar()
        show_all = tk.BooleanVar()
        remember = tk.BooleanVar()
        settings = preference_path()
        preferred = read_preferred_certificate(settings)
        excluded = {
            certificate_fingerprint(cert): reason
            for _, cert in entries if (reason := signing_exclusion(cert)) is not None
        }
        eligible = {certificate_fingerprint(cert) for _, cert in entries} - excluded.keys()
        ttk.Label(panel, textvariable=summary).pack(anchor="w")
        selection = tk.Listbox(panel, width=92, height=min(len(entries), 10), exportselection=False)
        selection.pack(fill="both", expand=True, pady=8)
        picked = []
        visible = []

        def update_selection(event=None):
            index = selection.curselection()
            fingerprint = certificate_fingerprint(visible[index[0]][1]) if index else ""
            remember.set(bool(fingerprint and fingerprint == preferred))
            remember_button.config(state="normal" if fingerprint in eligible else "disabled")
            use_button.config(state="normal" if index else "disabled")

        def refresh():
            visible[:] = visible_certificates(entries, eligible, preferred, show_all.get())
            selection.delete(0, "end")
            index = 0
            for row, (_, cert) in enumerate(visible):
                fingerprint = certificate_fingerprint(cert)
                holder = certificate_name(cert)
                issuer = cert.issuer.native.get("common_name") or cert.issuer.human_friendly
                expires = cert["tbs_certificate"]["validity"]["not_after"].native.date()
                annotation = f" · {excluded[fingerprint]}" if fingerprint in excluded else ""
                selection.insert("end", f"{holder} · {issuer} · Caduca {expires:%d/%m/%Y}{annotation}")
                if fingerprint == preferred:
                    index = row
            if visible:
                selection.selection_set(index)
                selection.see(index)
            if show_all.get():
                summary.set("Todos los certificados instalados con clave privada")
            elif preferred in eligible:
                summary.set("Tu certificado preferido")
            elif visible:
                summary.set("Certificados vigentes aptos para firmar")
            else:
                summary.set("No hay certificados vigentes aptos para firmar. Consulta «Mostrar todos».")
            update_selection()

        def accept(event=None):
            index = selection.curselection()
            if index:
                entry = visible[index[0]]
                fingerprint = certificate_fingerprint(entry[1])
                try:
                    if remember.get() and fingerprint in eligible:
                        save_preferred_certificate(settings, fingerprint)
                    elif fingerprint == preferred:
                        save_preferred_certificate(settings, "")
                except OSError:
                    messagebox.showwarning(
                        "Preferencia del certificado", "No se pudo guardar la preferencia del certificado.",
                        parent=dialog,
                    )
                picked.append(entry)
                dialog.destroy()

        options = ttk.Frame(panel)
        options.pack(fill="x", pady=(0, 8))
        ttk.Checkbutton(options, text="Mostrar todos", variable=show_all, command=refresh).pack(side="left")
        remember_button = ttk.Checkbutton(options, text="Recordar como mi certificado", variable=remember)
        remember_button.pack(side="left", padx=(16, 0))
        selection.bind("<<ListboxSelect>>", update_selection)
        selection.bind("<Return>", accept)
        selection.bind("<Double-Button-1>", accept)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        use_button = ttk.Button(panel, text="Usar certificado", command=accept)
        use_button.pack(side="right")
        ttk.Button(panel, text="Cancelar", command=dialog.destroy).pack(side="right", padx=8)
        refresh()
        selection.focus_set()
        self.window.wait_window(dialog)
        return picked[0] if picked else None

    def start(self):
        try:
            from core import InstalledSigner, from_pkcs12, identities, sign_pdf

            if self.mode.get() == "installed":
                entries = list(identities())
                if not entries:
                    raise ValueError("No se encontraron certificados RSA instalados con clave privada.")
                identity = self.pick_identity(entries)
                if identity is None:
                    return
                signer = InstalledSigner(identity)
            else:
                path = self.certificate_path or self.choose_certificate()
                if not path:
                    return
                password = PasswordDialog(self.window, "Contraseña").result
                if password is None:
                    return
                signer = from_pkcs12(path, password)
                del password
            if sys.platform == "darwin":
                destination = SavePdfDialog(self.window, self.source).result
            else:
                destination = filedialog.asksaveasfilename(
                    parent=self.window, title="Guardar PDF firmado", defaultextension=".pdf",
                    filetypes=[("Documento PDF", "*.pdf")], initialdir=self.source.parent,
                    initialfile=self.source.stem + "-firmado.pdf",
                    confirmoverwrite=False,
                )
            if not destination:
                return
            destination = Path(destination)
            if self.source.resolve() == destination.resolve() or (
                destination.exists() and self.source.samefile(destination)
            ):
                raise ValueError("Guarda el PDF firmado con un nombre diferente al del original.")
            replace_existing = destination.exists()
            if replace_existing and not ReplacePdfDialog(self.window, destination.name).result:
                return
            self.button.state(["disabled"])
            self.choose.state(["disabled"])
            self.close_button.state(["disabled"])
            self.preview.set_locked(True)
            self.status.set("Firmando…")
            self.job = self.executor.submit(
                sign_pdf, self.source, destination, signer, placement=self.preview.placement,
                replace_existing=replace_existing,
            )
            self.update_certificate_controls()
            self.window.after(100, self.poll, destination, signer, replace_existing)
        except Exception as error:
            messagebox.showerror("No se pudo preparar la firma", str(error), parent=self.window)

    def poll(self, destination, signer, replace_existing):
        if not self.job.done():
            self.window.after(100, self.poll, destination, signer, replace_existing)
            return
        from core import HybridPdfError, sign_pdf

        try:
            self.job.result()
            self.status.set("PDF firmado guardado.")
        except HybridPdfError:
            if messagebox.askyesno(
                "PDF con referencias híbridas",
                "Algunos visores pueden interpretar este PDF de forma distinta. "
                "Revisa el documento con el visor que usará el destinatario.\n\n"
                "¿Quieres firmarlo en modo de compatibilidad?",
                parent=self.window,
            ):
                self.job = self.executor.submit(
                    sign_pdf, self.source, destination, signer,
                    placement=self.preview.placement, allow_hybrid=True,
                    replace_existing=replace_existing,
                )
                self.window.after(100, self.poll, destination, signer, replace_existing)
                return
            self.status.set("Firma cancelada.")
        except Exception as error:
            self.status.set("No se pudo completar la firma.")
            messagebox.showerror("Error de firma", str(error), parent=self.window)
        self.job = None
        self.update_certificate_controls()
        self.preview.set_locked(False)
        self.update_selection()
        self.choose.state(["!disabled"])
        self.close_button.state(["!disabled"])

    def close(self):
        if self.job is None:
            self.preview.close_document()
            self.executor.shutdown()
            self.window.destroy()


if __name__ == "__main__":
    root = TkinterDnD.Tk()
    root.tk.call("package", "require", "msgcat")
    root.tk.call("::msgcat::mclocale", "es")
    if sys.platform == "win32":
        root.iconphoto(True, tk.PhotoImage(master=root, file=Path(__file__).with_name("icon.png")))
    App(root)
    root.mainloop()
