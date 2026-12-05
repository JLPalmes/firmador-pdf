from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from core import HybridPdfError, InstalledSigner, from_pkcs12, identities, sign_pdf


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
        window.minsize(510, 270)
        window.protocol("WM_DELETE_WINDOW", self.close)
        panel = ttk.Frame(window, padding=24)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Firmar un PDF", font=("TkDefaultFont", 20, "bold")).pack(anchor="w")
        ttk.Label(panel, textvariable=self.document, wraplength=450).pack(anchor="w", pady=(14, 4))
        self.choose = ttk.Button(panel, text="Elegir PDF…", command=self.choose_source)
        self.choose.pack(anchor="w")
        for value, label in (("installed", "Certificado instalado"), ("file", "Archivo .p12 o .pfx")):
            ttk.Radiobutton(panel, text=label, value=value, variable=self.mode).pack(anchor="w", pady=(6, 0))
        self.button = ttk.Button(panel, text="Firmar y guardar…", command=self.start, state="disabled")
        self.button.pack(anchor="w", pady=(12, 4))
        ttk.Label(panel, textvariable=self.status, wraplength=450).pack(anchor="w")

    def choose_source(self):
        path = filedialog.askopenfilename(parent=self.window, filetypes=[("Documento PDF", "*.pdf")])
        if path:
            self.source = Path(path)
            self.document.set(self.source.name)
            self.status.set("")
            self.button.state(["!disabled"])

    def pick_identity(self, entries):
        dialog = tk.Toplevel(self.window)
        dialog.title("Seleccionar certificado")
        dialog.transient(self.window)
        dialog.grab_set()
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Certificados instalados con clave privada").pack(anchor="w")
        selection = tk.Listbox(panel, width=82, height=min(len(entries), 10), exportselection=False)
        selection.pack(fill="both", expand=True, pady=8)
        for _, cert in entries:
            holder = cert.subject.native.get("common_name") or cert.subject.human_friendly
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
                entries = list(identities())
                if not entries:
                    raise ValueError("No hay certificados RSA con clave privada en el almacén del sistema.")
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
            self.status.set("Firmando…")
            self.job = self.executor.submit(sign_pdf, self.source, destination, signer)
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
                    sign_pdf, self.source, destination, signer, allow_hybrid=True
                )
                self.window.after(100, self.poll, destination, signer)
                return
            self.status.set("Firma cancelada.")
        except Exception as error:
            self.status.set("No se pudo completar la firma.")
            messagebox.showerror("Error de firma", str(error), parent=self.window)
        self.job = None
        self.button.state(["!disabled"])
        self.choose.state(["!disabled"])

    def close(self):
        if self.job is None:
            self.executor.shutdown()
            self.window.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
