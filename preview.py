import math
import tkinter as tk
from tkinter import ttk

class PdfPreview(ttk.Frame):
    def __init__(self, parent, on_selection):
        super().__init__(parent)
        self.on_selection = on_selection
        self.document = None
        self.page = None
        self.index = 0
        self.placement = None
        self.drag_start = None
        self.position = None
        self.image = None
        self.render_callback = None
        self.locked = False

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 8))
        self.previous = ttk.Button(toolbar, text="Anterior", command=lambda: self.change_page(-1))
        self.previous.pack(side="left")
        self.indicator = ttk.Label(toolbar, width=17, anchor="center")
        self.indicator.pack(side="left")
        self.next = ttk.Button(toolbar, text="Siguiente", command=lambda: self.change_page(1))
        self.next.pack(side="left")
        self.canvas = tk.Canvas(self, background="#e4e9ef", highlightthickness=0, cursor="arrow")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.schedule_render)
        self.canvas.bind("<ButtonPress-1>", self.begin_selection)
        self.canvas.bind("<B1-Motion>", self.drag_selection)
        self.canvas.bind("<ButtonRelease-1>", self.finish_selection)
        self.update_navigation()

    def load(self, path):
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(path)
        try:
            page = document[0]
        except Exception:
            document.close()
            raise
        self.close_document()
        self.document, self.page = document, page
        self.index = 0
        self.placement = None
        self.update_navigation()
        self.render()
        self.on_selection()

    def close_document(self):
        self.position = None
        if self.document is not None:
            self.document.close()
            self.document = None
            self.page = None

    def set_locked(self, locked):
        self.locked = locked
        if locked and self.drag_start is not None:
            self.drag_start = None
            self.canvas.config(cursor="arrow")
            self.show_selection()
        self.update_navigation()

    def update_navigation(self):
        count = len(self.document) if self.document is not None else 0
        self.indicator.config(text=f"Página {self.index + 1} de {count}" if count else "")
        self.previous.config(state="normal" if not self.locked and self.index else "disabled")
        self.next.config(state="normal" if not self.locked and self.index + 1 < count else "disabled")

    def change_page(self, direction):
        self.drag_start = None
        index = self.index + direction
        page = self.document[index]
        self.page.close()
        self.page, self.index = page, index
        self.update_navigation()
        self.render()

    def schedule_render(self, _event):
        if self.render_callback is not None:
            self.after_cancel(self.render_callback)
        self.render_callback = self.after(90, self.render)

    def render(self):
        if self.render_callback is not None:
            self.after_cancel(self.render_callback)
            self.render_callback = None
        self.canvas.delete("all")
        self.canvas.config(cursor="arrow")
        self.drag_start = None
        self.position = None
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.page is None:
            self.canvas.create_text(
                width // 2, height // 2, text="Abre o arrastra un PDF aquí",
                fill="#334155", font=("TkDefaultFont", 15),
            )
            return
        page_width, page_height = self.page.get_size()
        scale = max(0.01, min((width - 24) / page_width, (height - 24) / page_height))
        from PIL import ImageTk

        bitmap = self.page.render(scale=scale)
        try:
            self.position = bitmap.get_posconv(self.page)
            self.image = ImageTk.PhotoImage(bitmap.to_pil(), master=self.canvas)
        finally:
            bitmap.close()
        self.image_x = (width - self.image.width()) // 2
        self.image_y = (height - self.image.height()) // 2
        self.canvas.create_image(self.image_x, self.image_y, image=self.image, anchor="nw")
        self.show_selection()

    def show_selection(self):
        if self.placement and self.placement[0] == self.index:
            left, bottom, right, top = self.placement[1]
            start = self.position.to_bitmap(left, bottom)
            end = self.position.to_bitmap(right, top)
            self.draw_box(start, end)
        else:
            self.canvas.delete("selection")

    def bitmap_point(self, event):
        return (
            min(self.image.width(), max(0, event.x - self.image_x)),
            min(self.image.height(), max(0, event.y - self.image_y)),
        )

    def draw_box(self, start, end):
        self.canvas.delete("selection")
        self.canvas.create_rectangle(
            self.image_x + start[0], self.image_y + start[1],
            self.image_x + end[0], self.image_y + end[1],
            outline="#1d4ed8", width=2, dash=(5, 3), tags="selection",
        )

    def begin_selection(self, event):
        if self.position is None or self.locked:
            return
        point = self.bitmap_point(event)
        if 0 < point[0] < self.image.width() and 0 < point[1] < self.image.height():
            self.drag_start = point
            self.canvas.config(cursor="crosshair")

    def drag_selection(self, event):
        if self.drag_start is not None:
            self.draw_box(self.drag_start, self.bitmap_point(event))

    def finish_selection(self, event):
        if self.drag_start is None:
            return
        start, end = self.drag_start, self.bitmap_point(event)
        self.drag_start = None
        self.canvas.config(cursor="arrow")
        if abs(start[0] - end[0]) >= 12 and abs(start[1] - end[1]) >= 12:
            self.placement = (self.index, pdf_rectangle(self.position, start, end))
        self.show_selection()
        self.on_selection()


def pdf_rectangle(position, start, end):
    x1, y1 = position.to_page(*start)
    x2, y2 = position.to_page(*end)
    return (
        math.floor(min(x1, x2)), math.floor(min(y1, y2)),
        math.ceil(max(x1, x2)), math.ceil(max(y1, y2)),
    )
