from __future__ import annotations

import posixpath
import shlex
import sys
from pathlib import Path
from typing import Callable

import paramiko


LogFn = Callable[[str], None]


def runtime_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_path(relative: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative
    return Path(__file__).resolve().parent / relative


def run(ssh: paramiko.SSHClient, command: str, timeout: int = 60) -> tuple[int, str, str]:
    stdin, stdout, stderr = ssh.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    return code, out, err


def collect_package(
    *,
    host: str,
    user: str,
    password: str,
    port: int,
    script: Path,
    out_dir: Path,
    rootfs: str = "",
    remote_dir: str = "/tmp/roslander_support_collect",
    log: LogFn | None = None,
) -> Path:
    def emit(message: str) -> None:
        if log:
            log(message)
        else:
            print(message)

    script = Path(script)
    if not script.is_file():
        raise FileNotFoundError(f"Collector script not found: {script}")

    out_dir.mkdir(parents=True, exist_ok=True)

    emit(f"Connecting to {user}@{host}:{port} ...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(
        host,
        username=user,
        password=password,
        port=port,
        timeout=12,
        banner_timeout=20,
        auth_timeout=20,
    )

    try:
        remote_script_dir = posixpath.join(remote_dir, "scripts")
        remote_script = posixpath.join(remote_script_dir, "robot-support-roslander-collect.sh")
        remote_pkg_dir = posixpath.join(remote_dir, "diagnostic_packages")

        emit("Preparing remote working directory ...")
        code, out, err = run(
            ssh,
            f"rm -rf {shlex.quote(remote_dir)} && mkdir -p {shlex.quote(remote_script_dir)}",
            timeout=30,
        )
        if code != 0:
            raise RuntimeError(f"Failed to prepare remote directory:\n{out}\n{err}")

        emit("Uploading read-only collector script ...")
        sftp = ssh.open_sftp()
        try:
            sftp.put(str(script), remote_script)
            sftp.chmod(remote_script, 0o755)
        finally:
            sftp.close()

        env = ""
        if rootfs.strip():
            env = f"ROSLANDER_ROOTFS={shlex.quote(rootfs.strip())} "

        command = f"cd {shlex.quote(remote_dir)} && {env}{shlex.quote(remote_script)}"
        emit(f"Remote command: {command}")
        emit("Collecting, please wait 1-5 minutes ...")
        code, out, err = run(ssh, command, timeout=420)
        if out:
            emit(out.rstrip())
        if err:
            emit("--- STDERR ---")
            emit(err.rstrip())
        if code != 0:
            raise RuntimeError(f"Remote collector failed with exit code {code}")

        find_cmd = (
            f"find {shlex.quote(remote_pkg_dir)} -maxdepth 1 -type f "
            f"-name 'robot-support-roslander-*.tar.gz' -printf '%T@ %p\\n' "
            "| sort -nr | head -1 | cut -d' ' -f2-"
        )
        code, out, err = run(ssh, find_cmd, timeout=30)
        remote_pkg = out.strip()
        if code != 0 or not remote_pkg:
            raise RuntimeError(f"No diagnostic package found on remote host:\n{out}\n{err}")

        local_pkg = out_dir / Path(remote_pkg).name
        emit(f"Downloading package: {remote_pkg}")
        sftp = ssh.open_sftp()
        try:
            sftp.get(remote_pkg, str(local_pkg))
        finally:
            sftp.close()

        emit(f"Downloaded: {local_pkg}")
        return local_pkg
    finally:
        ssh.close()

