from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinterdnd2 import DND_FILES, TkinterDnD

from core import HybridPdfError, InstalledSigner, certificate_name, from_pkcs12, identities, sign_pdf
from preview import PdfPreview


class App:
    def __init__(self, window):
        self.window = window
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.source = None
        self.mode = tk.StringVar(value="installed")
        self.document = tk.StringVar(value="Ningún documento seleccionado")
        self.status = tk.StringVar()
        window.title("Firmador de PDF")
        window.geometry("860x730")
        window.minsize(610, 490)
        window.protocol("WM_DELETE_WINDOW", self.close)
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
            ttk.Radiobutton(controls, text=label, value=value, variable=self.mode).pack(side="left", padx=(0, 10))
        self.button = ttk.Button(controls, text="Firmar y guardar…", command=self.start, state="disabled")
        self.button.pack(side="right")
        ttk.Label(panel, textvariable=self.status, wraplength=550).pack(anchor="w", pady=(4, 0))
        for target in (window, panel, self.preview.canvas):
            target.drop_target_register(DND_FILES)
            target.dnd_bind("<<Drop>>", self.drop_source)

    def choose_source(self):
        path = filedialog.askopenfilename(parent=self.window, filetypes=[("Documento PDF", "*.pdf")])
        if path:
            self.open_source(path)

    def drop_source(self, event):
        if self.job is not None or self.window.grab_current() is not None:
            return "refuse_drop"
        paths = self.window.tk.splitlist(event.data)
        if len(paths) != 1:
            self.status.set("Arrastra un solo PDF cada vez.")
            return "refuse_drop"
        return "copy" if self.open_source(paths[0]) else "refuse_drop"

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
        dialog = tk.Toplevel(self.window)
        dialog.title("Seleccionar certificado")
        dialog.transient(self.window)
        dialog.grab_set()
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Certificados personales de firma").pack(anchor="w")
        selection = tk.Listbox(panel, width=82, height=min(len(entries), 10), exportselection=False)
        selection.pack(fill="both", expand=True, pady=8)
        for _, cert in entries:
            holder = certificate_name(cert)
            issuer = cert.issuer.native.get("common_name") or cert.issuer.human_friendly
            expires = cert["tbs_certificate"]["validity"]["not_after"].native.date()
            selection.insert("end", f"{holder} · {issuer} · Caduca {expires:%d/%m/%Y}")
        selection.selection_set(0)
        selection.focus_set()
        picked = []

        def accept(event=None):
            index = selection.curselection()
            if index:
                picked.append(entries[index[0]])
                dialog.destroy()

        selection.bind("<Return>", accept)
        selection.bind("<Double-Button-1>", accept)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        ttk.Button(panel, text="Usar certificado", command=accept).pack(side="right")
        ttk.Button(panel, text="Cancelar", command=dialog.destroy).pack(side="right", padx=8)
        self.window.wait_window(dialog)
        return picked[0] if picked else None

    def start(self):
        try:
            if self.mode.get() == "installed":
                rejections = Counter()
                entries = list(identities(rejections))
                if not entries:
                    if not rejections:
                        raise ValueError("El almacén del usuario no devolvió certificados con clave privada.")
                    details = "\n".join(f"{count} × {reason}" for reason, count in rejections.most_common())
                    raise ValueError(f"No se encontró un certificado personal de firma.\n\n"
                                     f"Motivos de exclusión:\n{details}")
                identity = self.pick_identity(entries)
                if identity is None:
                    return
                signer = InstalledSigner(identity)
            else:
                path = filedialog.askopenfilename(parent=self.window,
                    title="Copia del certificado", filetypes=[("Certificado PKCS#12", ("*.p12", "*.pfx"))])
                if not path:
                    return
                password = simpledialog.askstring("Contraseña", "Contraseña de la copia del certificado",
                                                  parent=self.window, show="•")
                if password is None:
                    return
                signer = from_pkcs12(path, password)
                del password
            destination = filedialog.asksaveasfilename(
                parent=self.window, title="Guardar PDF firmado", defaultextension=".pdf",
                filetypes=[("Documento PDF", "*.pdf")], initialdir=self.source.parent,
                initialfile=self.source.stem + "-firmado.pdf",
            )
            if not destination:
                return
            self.button.state(["disabled"])
            self.choose.state(["disabled"])
            self.preview.set_locked(True)
            self.status.set("Firmando…")
            self.job = self.executor.submit(
                sign_pdf, self.source, destination, signer, placement=self.preview.placement
            )
            self.window.after(100, self.poll, destination, signer)
        except Exception as error:
            messagebox.showerror("No se pudo preparar la firma", str(error), parent=self.window)

    def poll(self, destination, signer):
        if not self.job.done():
            self.window.after(100, self.poll, destination, signer)
            return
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
                    placement=self.preview.placement, allow_hybrid=True
                )
                self.window.after(100, self.poll, destination, signer)
                return
            self.status.set("Firma cancelada.")
        except Exception as error:
            self.status.set("No se pudo completar la firma.")
            messagebox.showerror("Error de firma", str(error), parent=self.window)
        self.job = None
        self.preview.set_locked(False)
        self.update_selection()
        self.choose.state(["!disabled"])

    def close(self):
        if self.job is None:
            self.preview.close_document()
            self.executor.shutdown()
            self.window.destroy()


if __name__ == "__main__":
    root = TkinterDnD.Tk()
    App(root)
    root.mainloop()
