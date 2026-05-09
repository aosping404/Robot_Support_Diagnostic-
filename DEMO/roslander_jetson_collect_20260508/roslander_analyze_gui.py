from __future__ import annotations

import os
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from roslander_analyzer_core import analyze_packages
from roslander_support_core import runtime_base_dir


class AnalyzeApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.base_dir = runtime_base_dir()
        self.diag_var = tk.StringVar()
        self.base_var = tk.StringVar()
        self.out_var = tk.StringVar(value=str(self.base_dir / "analysis_output"))

        root.title("RosLander Jetson 诊断分析工具")
        root.geometry("820x560")
        root.minsize(760, 520)
        self._build()
        self._autofill()

    def _build(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="RosLander Jetson 诊断分析", font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        ttk.Label(outer, text="选择客户诊断包和黄金基线包，生成中文 Markdown 分析报告。", foreground="#555").pack(anchor="w", pady=(4, 14))

        form = ttk.LabelFrame(outer, text="输入文件", padding=12)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        self._file_row(form, 0, "客户诊断包", self.diag_var, self._choose_diag)
        self._file_row(form, 1, "黄金基线包", self.base_var, self._choose_base)
        self._file_row(form, 2, "输出目录", self.out_var, self._choose_out_dir, directory=True)

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=12)
        ttk.Button(actions, text="开始分析", command=self._analyze).pack(side="left")
        ttk.Button(actions, text="打开输出目录", command=self._open_out_dir).pack(side="left", padx=8)
        ttk.Button(actions, text="重新扫描最新包", command=self._autofill).pack(side="left")

        log_frame = ttk.LabelFrame(outer, text="结果", padding=8)
        log_frame.pack(fill="both", expand=True)
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.text = tk.Text(log_frame, wrap="word")
        self.text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scroll.set)

    def _file_row(self, parent: ttk.Frame, row: int, label: str, variable: tk.StringVar, command, directory: bool = False) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=5)
        ttk.Button(parent, text="选择", command=command).grid(row=row, column=2, padx=(8, 0), pady=5)

    def _latest_package(self, folder: str) -> Path | None:
        path = self.base_dir / folder
        if not path.is_dir():
            return None
        packages = sorted(path.glob("robot-support-roslander-*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
        return packages[0] if packages else None

    def _autofill(self) -> None:
        diag = self._latest_package("diagnostic_packages")
        base = self._latest_package("baseline_packages")
        if diag:
            self.diag_var.set(str(diag))
        if base:
            self.base_var.set(str(base))
        self._log("已扫描默认目录。")

    def _choose_diag(self) -> None:
        path = filedialog.askopenfilename(title="选择客户诊断包", filetypes=[("tar.gz", "*.tar.gz"), ("All files", "*.*")])
        if path:
            self.diag_var.set(path)

    def _choose_base(self) -> None:
        path = filedialog.askopenfilename(title="选择黄金基线包", filetypes=[("tar.gz", "*.tar.gz"), ("All files", "*.*")])
        if path:
            self.base_var.set(path)

    def _choose_out_dir(self) -> None:
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.out_var.set(path)

    def _open_out_dir(self) -> None:
        path = Path(self.out_var.get()).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)

    def _log(self, message: str) -> None:
        self.text.insert("end", message + "\n")
        self.text.see("end")

    def _analyze(self) -> None:
        diag = Path(self.diag_var.get()).expanduser()
        base_text = self.base_var.get().strip()
        base = Path(base_text).expanduser() if base_text else None
        if not diag.is_file():
            messagebox.showerror("文件错误", "请选择有效的客户诊断包。")
            return
        if base and not base.is_file():
            messagebox.showerror("文件错误", "请选择有效的黄金基线包，或清空该输入。")
            return
        try:
            report = analyze_packages(diag, base, Path(self.out_var.get()).expanduser())
            self._log(f"分析完成: {report}")
            messagebox.showinfo("分析完成", f"报告已生成：\n{report}")
            try:
                subprocess.Popen(["explorer.exe", f"/select,{report}"])
            except Exception:
                pass
        except Exception as exc:
            self._log(f"分析失败: {exc}")
            messagebox.showerror("分析失败", str(exc))


def main() -> None:
    root = tk.Tk()
    AnalyzeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

