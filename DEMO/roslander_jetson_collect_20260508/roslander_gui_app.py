from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from roslander_support_core import collect_package, resource_path, runtime_base_dir


MODE_CONFIG = {
    "diagnostic": {
        "title": "RosLander Jetson 诊断包采集工具",
        "heading": "RosLander Jetson 诊断包采集",
        "button": "开始采集诊断包",
        "out_dir": "diagnostic_packages",
        "done": "诊断包采集完成",
        "note": "用于客户问题机器。脚本只读采集，不修改系统，不控制机器人运动。",
    },
    "baseline": {
        "title": "RosLander Jetson 黄金基线采集工具",
        "heading": "RosLander Jetson 黄金基线采集",
        "button": "开始采集黄金基线",
        "out_dir": "baseline_packages",
        "done": "黄金基线采集完成",
        "note": "只用于功能确认正常的工程机/样机。不要采客户故障机器。",
    },
}


class CollectApp:
    def __init__(self, root: tk.Tk, mode: str) -> None:
        self.root = root
        self.mode = mode
        self.config = MODE_CONFIG[mode]
        self.base_dir = runtime_base_dir()
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.worker: threading.Thread | None = None

        root.title(self.config["title"])
        root.geometry("820x620")
        root.minsize(760, 560)

        self.host_var = tk.StringVar()
        self.user_var = tk.StringVar(value="ubuntu")
        self.password_var = tk.StringVar(value="ubuntu")
        self.port_var = tk.StringVar(value="22")
        self.rootfs_var = tk.StringVar()
        self.out_dir_var = tk.StringVar(value=str(self.base_dir / self.config["out_dir"]))

        self._build()
        self._poll_logs()

    def _build(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        heading = ttk.Label(outer, text=self.config["heading"], font=("Microsoft YaHei UI", 16, "bold"))
        heading.pack(anchor="w")
        note = ttk.Label(outer, text=self.config["note"], foreground="#555")
        note.pack(anchor="w", pady=(4, 14))

        form = ttk.LabelFrame(outer, text="连接信息", padding=12)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        self._row(form, 0, "目标 IP", self.host_var)
        self._row(form, 1, "SSH 账号", self.user_var)
        self._row(form, 2, "SSH 密码", self.password_var, show="*")
        self._row(form, 3, "SSH 端口", self.port_var)

        ttk.Label(form, text="离线 rootfs").grid(row=4, column=0, sticky="w", pady=5)
        ttk.Entry(form, textvariable=self.rootfs_var).grid(row=4, column=1, sticky="ew", pady=5)
        ttk.Button(form, text="选择", command=self._choose_rootfs).grid(row=4, column=2, padx=(8, 0), pady=5)

        ttk.Label(form, text="输出目录").grid(row=5, column=0, sticky="w", pady=5)
        ttk.Entry(form, textvariable=self.out_dir_var).grid(row=5, column=1, sticky="ew", pady=5)
        ttk.Button(form, text="选择", command=self._choose_out_dir).grid(row=5, column=2, padx=(8, 0), pady=5)

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=12)
        self.start_btn = ttk.Button(actions, text=self.config["button"], command=self._start)
        self.start_btn.pack(side="left")
        ttk.Button(actions, text="打开输出目录", command=self._open_out_dir).pack(side="left", padx=8)
        ttk.Button(actions, text="清空日志", command=self._clear_log).pack(side="left")

        log_frame = ttk.LabelFrame(outer, text="运行日志", padding=8)
        log_frame.pack(fill="both", expand=True)
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, wrap="word", height=18)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scroll.set)

    def _row(self, parent: ttk.Frame, row: int, label: str, variable: tk.StringVar, show: str | None = None) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(parent, textvariable=variable, show=show).grid(row=row, column=1, columnspan=2, sticky="ew", pady=5)

    def _choose_rootfs(self) -> None:
        path = filedialog.askdirectory(title="选择离线 rootfs 挂载目录")
        if path:
            self.rootfs_var.set(path)

    def _choose_out_dir(self) -> None:
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.out_dir_var.set(path)

    def _open_out_dir(self) -> None:
        path = Path(self.out_dir_var.get()).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", "end")

    def _append_log(self, message: str) -> None:
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")

    def _queue_log(self, message: str) -> None:
        self.log_queue.put(message)

    def _poll_logs(self) -> None:
        while True:
            try:
                message = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self._append_log(message)
        self.root.after(120, self._poll_logs)

    def _start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        host = self.host_var.get().strip()
        if not host:
            messagebox.showerror("缺少 IP", "请输入目标 IP。")
            return
        try:
            port = int(self.port_var.get().strip() or "22")
        except ValueError:
            messagebox.showerror("端口错误", "SSH 端口必须是数字。")
            return

        self.start_btn.configure(state="disabled")
        self._queue_log("=" * 60)
        self._queue_log(self.config["heading"])
        self._queue_log(f"Target: {self.user_var.get().strip() or 'ubuntu'}@{host}:{port}")

        self.worker = threading.Thread(
            target=self._run_collect,
            args=(host, port),
            daemon=True,
        )
        self.worker.start()

    def _run_collect(self, host: str, port: int) -> None:
        try:
            local_pkg = collect_package(
                host=host,
                user=self.user_var.get().strip() or "ubuntu",
                password=self.password_var.get() or "ubuntu",
                port=port,
                script=resource_path("scripts/robot-support-roslander-collect.sh"),
                out_dir=Path(self.out_dir_var.get()).expanduser(),
                rootfs=self.rootfs_var.get().strip(),
                log=self._queue_log,
            )
            self._queue_log("")
            self._queue_log(self.config["done"])
            self._queue_log(str(local_pkg))
            self.root.after(0, lambda: self._finish_success(local_pkg))
        except Exception as exc:
            message = str(exc)
            self._queue_log("")
            self._queue_log(f"采集失败: {message}")
            self.root.after(0, lambda: messagebox.showerror("采集失败", message))
        finally:
            self.root.after(0, lambda: self.start_btn.configure(state="normal"))

    def _finish_success(self, package: Path) -> None:
        messagebox.showinfo(self.config["done"], f"文件已保存：\n{package}")
        try:
            subprocess.Popen(["explorer.exe", f"/select,{package}"])
        except Exception:
            pass


def main(mode: str) -> None:
    root = tk.Tk()
    CollectApp(root, mode)
    root.mainloop()
