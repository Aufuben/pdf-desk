from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from pdf_desk.core import (
    CannotShrinkError,
    PdfDeskError,
    compress_pdf,
    merge_pdfs,
    rotate_pdf,
    split_pdf,
    stamp_pdf,
    strip_meta_pdf,
)

OPERATIONS = (
    "merge",
    "split",
    "rotate",
    "compress",
    "strip-meta",
    "stamp",
)

_EXTRA_OPTIONS = {
    "merge": (),
    "split": ("pages",),
    "rotate": ("pages", "degrees"),
    "compress": (),
    "strip-meta": (),
    "stamp": ("text",),
}

_PDF_FILETYPES = (("PDF files", "*.pdf"), ("All files", "*.*"))


def extra_option_keys(operation: str) -> tuple[str, ...]:
    try:
        return _EXTRA_OPTIONS[operation]
    except KeyError as exc:
        raise PdfDeskError(f"unknown operation: {operation}") from exc


def to_absolute_path(path: str | Path) -> str:
    text = str(path).strip()
    if not text:
        return ""
    return str(Path(text).expanduser().resolve())


def run_operation(
    operation: str,
    *,
    inputs: Sequence[str | Path],
    output: str | Path,
    pages: str = "all",
    degrees: int | None = None,
    text: str = "",
) -> Path | list[Path]:
    extra_option_keys(operation)
    srcs = [Path(p) for p in inputs]
    dest = Path(output)
    if not srcs:
        raise PdfDeskError("choose at least one input path")
    if not str(output).strip():
        raise PdfDeskError("choose an output path")

    if operation == "merge":
        return merge_pdfs(srcs, dest)
    if len(srcs) != 1:
        raise PdfDeskError(f"{operation} requires exactly one input PDF")
    src = srcs[0]
    if operation == "split":
        return split_pdf(src, dest, pages=pages or "all")
    if operation == "rotate":
        if degrees is None:
            raise PdfDeskError("rotate requires degrees")
        return rotate_pdf(src, dest, pages=pages, degrees=degrees)
    if operation == "compress":
        return compress_pdf(src, dest)
    if operation == "strip-meta":
        return strip_meta_pdf(src, dest)
    return stamp_pdf(src, dest, text=text)


def launch() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print(
            "pdf-desk: tkinter is not available in this Python. Use the CLI instead.",
            file=sys.stderr,
        )
        return 1
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"pdf-desk: could not open a window ({exc})", file=sys.stderr)
        return 1
    PdfDeskApp(root, tk=tk, ttk=ttk, filedialog=filedialog, messagebox=messagebox)
    root.mainloop()
    return 0


class PdfDeskApp:
    def __init__(self, root, *, tk, ttk, filedialog, messagebox) -> None:
        self.root = root
        self.tk = tk
        self.ttk = ttk
        self.filedialog = filedialog
        self.messagebox = messagebox
        self._last_dir = str(Path.home())

        root.title("pdf-desk")
        root.minsize(640, 420)

        self.operation = tk.StringVar(value="merge")
        self.single_input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.pages_var = tk.StringVar(value="all")
        self.degrees_var = tk.StringVar(value="90")
        self.text_var = tk.StringVar()
        self.status_var = tk.StringVar(value="")

        self._build()
        self._on_operation_changed()

    def _build(self) -> None:
        tk, ttk = self.tk, self.ttk
        pad = {"padx": 10, "pady": 6}
        root = self.root
        root.columnconfigure(1, weight=1)

        ttk.Label(root, text="操作").grid(row=0, column=0, sticky="w", **pad)
        op_box = ttk.Combobox(
            root,
            textvariable=self.operation,
            values=OPERATIONS,
            state="readonly",
            width=16,
        )
        op_box.grid(row=0, column=1, sticky="w", **pad)
        op_box.bind("<<ComboboxSelected>>", lambda _e: self._on_operation_changed())

        ttk.Label(root, text="输入路径").grid(row=1, column=0, sticky="nw", **pad)
        self.input_entry = ttk.Entry(root, textvariable=self.single_input_var)
        self.input_entry.grid(row=1, column=1, sticky="ew", **pad)
        self.input_entry.bind("<FocusOut>", lambda _e: self._absolutize_var(self.single_input_var))

        list_frame = ttk.Frame(root)
        self.list_frame = list_frame
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)
        self.input_list = tk.Listbox(list_frame, height=6, exportselection=False)
        yscroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.input_list.yview)
        xscroll = ttk.Scrollbar(list_frame, orient="horizontal", command=self.input_list.xview)
        self.input_list.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.input_list.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")

        self.input_browse_btn = ttk.Button(root, text="浏览…", command=self._browse_input)
        self.input_browse_btn.grid(row=1, column=2, sticky="n", padx=(0, 10), pady=6)

        self.remove_btn = ttk.Button(root, text="移除", command=self._remove_selected)

        ttk.Label(root, text="输出路径").grid(row=4, column=0, sticky="w", **pad)
        self.output_entry = ttk.Entry(root, textvariable=self.output_var)
        self.output_entry.grid(row=4, column=1, sticky="ew", **pad)
        self.output_entry.bind("<FocusOut>", lambda _e: self._absolutize_var(self.output_var))
        ttk.Button(root, text="浏览…", command=self._browse_output).grid(
            row=4, column=2, sticky="e", padx=(0, 10), pady=6
        )

        self.pages_label = ttk.Label(root, text="页码")
        self.pages_entry = ttk.Entry(root, textvariable=self.pages_var)
        self.degrees_label = ttk.Label(root, text="角度")
        self.degrees_entry = ttk.Entry(root, textvariable=self.degrees_var)
        self.text_label = ttk.Label(root, text="水印文字")
        self.text_entry = ttk.Entry(root, textvariable=self.text_var)

        ttk.Button(root, text="运行", command=self._run).grid(
            row=8, column=1, sticky="w", **pad
        )
        ttk.Label(root, textvariable=self.status_var, wraplength=520).grid(
            row=9, column=0, columnspan=3, sticky="w", **pad
        )

    def _on_operation_changed(self) -> None:
        merge = self.operation.get() == "merge"
        if merge:
            self.input_entry.grid_remove()
            self.list_frame.grid(row=1, column=1, sticky="nsew", padx=10, pady=6)
            self.root.rowconfigure(1, weight=1)
            self.remove_btn.grid(row=3, column=1, sticky="w", padx=10, pady=(0, 6))
            self._seed_list_from_entry()
        else:
            self.list_frame.grid_remove()
            self.root.rowconfigure(1, weight=0)
            self.input_entry.grid(row=1, column=1, sticky="ew", padx=10, pady=6)
            self.remove_btn.grid_remove()
            self._seed_entry_from_list()

        keys = extra_option_keys(self.operation.get())
        self._toggle_extra(self.pages_label, self.pages_entry, 5, "pages" in keys)
        self._toggle_extra(self.degrees_label, self.degrees_entry, 6, "degrees" in keys)
        self._toggle_extra(self.text_label, self.text_entry, 7, "text" in keys)

    def _toggle_extra(self, label, entry, row: int, show: bool) -> None:
        if show:
            label.grid(row=row, column=0, sticky="w", padx=10, pady=6)
            entry.grid(row=row, column=1, sticky="ew", padx=10, pady=6)
        else:
            label.grid_remove()
            entry.grid_remove()

    def _absolutize_var(self, var) -> None:
        value = var.get().strip()
        if value:
            var.set(to_absolute_path(value))

    def _list_paths(self) -> list[str]:
        return [self.input_list.get(i) for i in range(self.input_list.size())]

    def _seed_list_from_entry(self) -> None:
        current = self.single_input_var.get().strip()
        if current and not self._list_paths():
            self.input_list.insert("end", to_absolute_path(current))

    def _seed_entry_from_list(self) -> None:
        paths = self._list_paths()
        if paths and not self.single_input_var.get().strip():
            self.single_input_var.set(paths[0])
        elif len(paths) == 1:
            self.single_input_var.set(paths[0])
        elif len(paths) > 1:
            self.single_input_var.set(paths[0])

    def _remember_dir(self, path: str) -> None:
        candidate = Path(path)
        folder = candidate if candidate.is_dir() else candidate.parent
        if folder.exists():
            self._last_dir = str(folder)

    def _browse_input(self) -> None:
        if self.operation.get() == "merge":
            self._add_inputs()
            return
        chosen = self.filedialog.askopenfilename(
            title="选择输入 PDF",
            initialdir=self._last_dir,
            filetypes=_PDF_FILETYPES,
        )
        if not chosen:
            return
        absolute = to_absolute_path(chosen)
        self.single_input_var.set(absolute)
        self._remember_dir(absolute)

    def _add_inputs(self) -> None:
        chosen = self.filedialog.askopenfilenames(
            title="选择输入 PDF",
            initialdir=self._last_dir,
            filetypes=_PDF_FILETYPES,
        )
        existing = set(self._list_paths())
        for item in chosen:
            absolute = to_absolute_path(item)
            if absolute not in existing:
                self.input_list.insert("end", absolute)
                existing.add(absolute)
            self._remember_dir(absolute)

    def _remove_selected(self) -> None:
        for index in reversed(self.input_list.curselection()):
            self.input_list.delete(index)

    def _browse_output(self) -> None:
        if self.operation.get() == "split":
            chosen = self.filedialog.askdirectory(
                title="选择输出目录",
                initialdir=self._last_dir,
            )
        else:
            chosen = self.filedialog.asksaveasfilename(
                title="选择输出 PDF",
                initialdir=self._last_dir,
                defaultextension=".pdf",
                filetypes=_PDF_FILETYPES,
            )
        if not chosen:
            return
        absolute = to_absolute_path(chosen)
        self.output_var.set(absolute)
        self._remember_dir(absolute)

    def _current_inputs(self) -> list[str]:
        if self.operation.get() == "merge":
            return [to_absolute_path(p) for p in self._list_paths() if p.strip()]
        value = self.single_input_var.get().strip()
        return [to_absolute_path(value)] if value else []

    def _run(self) -> None:
        operation = self.operation.get()
        try:
            inputs = self._current_inputs()
            output = to_absolute_path(self.output_var.get())
            if operation == "merge":
                self.input_list.delete(0, "end")
                for path in inputs:
                    self.input_list.insert("end", path)
            else:
                if inputs:
                    self.single_input_var.set(inputs[0])
            self.output_var.set(output)

            extras = extra_option_keys(operation)
            kwargs: dict[str, object] = {}
            if "pages" in extras:
                kwargs["pages"] = self.pages_var.get().strip() or "all"
            if "degrees" in extras:
                raw = self.degrees_var.get().strip()
                if not raw:
                    raise PdfDeskError("rotate requires degrees")
                try:
                    kwargs["degrees"] = int(raw)
                except ValueError as exc:
                    raise PdfDeskError("degrees must be an integer") from exc
            if "text" in extras:
                kwargs["text"] = self.text_var.get()

            written = run_operation(operation, inputs=inputs, output=output, **kwargs)
            if isinstance(written, list):
                names = ", ".join(str(path.resolve()) for path in written)
                message = f"已写入 {len(written)} 个文件：{names}"
            else:
                message = f"已写入 {written.resolve()}"
            self.status_var.set(message)
        except CannotShrinkError as exc:
            self._fail(str(exc))
        except PdfDeskError as exc:
            self._fail(str(exc))
        except Exception as exc:  # noqa: BLE001 — surface unexpected GUI failures
            self._fail(str(exc))

    def _fail(self, message: str) -> None:
        self.status_var.set(message)
        self.messagebox.showerror("pdf-desk", message)
