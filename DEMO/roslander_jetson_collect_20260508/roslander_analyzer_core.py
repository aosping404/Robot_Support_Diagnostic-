from __future__ import annotations

import datetime as dt
import json
import tarfile
from pathlib import Path


TEXT_LIMIT = 512_000


def _read_member_text(tar: tarfile.TarFile, suffix: str) -> str:
    matches = [m for m in tar.getmembers() if m.isfile() and m.name.endswith(suffix)]
    if not matches:
        return ""
    member = matches[0]
    if member.size > TEXT_LIMIT:
        return f"[file too large: {member.size} bytes]"
    fh = tar.extractfile(member)
    if not fh:
        return ""
    return fh.read().decode("utf-8", "replace")


def _read_all_hashes(tar: tarfile.TarFile) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for member in tar.getmembers():
        if not member.isfile() or "/hashes/" not in member.name:
            continue
        if not (member.name.endswith(".sha256") or member.name.endswith(".txt")):
            continue
        fh = tar.extractfile(member)
        if not fh:
            continue
        text = fh.read().decode("utf-8", "replace")
        entries: dict[str, str] = {}
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("MISSING"):
                parts = line.split(None, 1)
                if len(parts) == 2:
                    entries[parts[1]] = "MISSING"
                continue
            parts = line.split(None, 1)
            if len(parts) == 2 and len(parts[0]) >= 32:
                entries[parts[1]] = parts[0]
        result[member.name.split("/hashes/", 1)[1]] = entries
    return result


def _package_label(path: Path) -> str:
    return path.name


def _meta(tar: tarfile.TarFile) -> dict:
    text = _read_member_text(tar, "diagnostics_meta.json")
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text[:1000]}


def _contains_problem(text: str, patterns: list[str]) -> list[str]:
    lowered = text.lower()
    return [p for p in patterns if p.lower() in lowered]


def analyze_packages(diagnostic_pkg: Path, baseline_pkg: Path | None, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    report = out_dir / f"roslander_analysis_{timestamp}.md"

    lines: list[str] = []
    lines.append("# RosLander 诊断分析报告")
    lines.append("")
    lines.append(f"- 客户诊断包: `{_package_label(diagnostic_pkg)}`")
    if baseline_pkg:
        lines.append(f"- 黄金基线包: `{_package_label(baseline_pkg)}`")
    else:
        lines.append("- 黄金基线包: 未选择")
    lines.append(f"- 分析时间: `{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`")
    lines.append("")

    with tarfile.open(diagnostic_pkg, "r:gz") as diag_tar:
        diag_meta = _meta(diag_tar)
        diag_hashes = _read_all_hashes(diag_tar)
        diag_dev = _read_member_text(diag_tar, "devices/dev_listing.txt")
        diag_ros_nodes = _read_member_text(diag_tar, "ros/rosnode_list.txt")
        diag_topics = _read_member_text(diag_tar, "ros/rostopic_list.txt")
        diag_env = _read_member_text(diag_tar, "ros/env.txt")
        diag_start = _read_member_text(diag_tar, "services/start_app_node.status.txt")
        diag_usb = _read_member_text(diag_tar, "host/lsusb.txt")
        diag_errors = _read_member_text(diag_tar, "logs/ros_recent_errors.txt")

    lines.append("## 1. 包身份")
    lines.append("")
    if diag_meta:
        for key in ["model_id", "host_id", "timestamp", "rootfs_mode", "expected_ros", "expected_workspace"]:
            if key in diag_meta:
                lines.append(f"- {key}: `{diag_meta[key]}`")
    else:
        lines.append("- 未找到 `diagnostics_meta.json`。")
    lines.append("")

    lines.append("## 2. 关键运行状态")
    lines.append("")
    findings: list[tuple[str, str]] = []
    if "Active: active (running)" not in diag_start:
        findings.append(("P1", "`start_app_node.service` 未确认处于 active/running。"))
    if "/dev/rrc" not in diag_dev or "No such file" in diag_dev:
        findings.append(("P1", "设备列表中未稳定确认 `/dev/rrc`、雷达或手柄设备，需检查 USB/udev/接线。"))
    if not diag_ros_nodes.strip() or "ERROR" in diag_ros_nodes:
        findings.append(("P1", "`rosnode list` 异常或无输出，ROS master/环境可能未启动。"))
    if "/scan" not in diag_topics and "/scan_raw" not in diag_topics:
        findings.append(("P1", "ROS topic 中未看到 `/scan` 或 `/scan_raw`，雷达/SLAM 前置条件可能失败。"))
    if "camera" not in diag_topics.lower() and "astra" not in diag_topics.lower() and "gemini" not in diag_topics.lower():
        findings.append(("P2", "ROS topic 中未看到明显相机 topic，若客户反馈视觉问题需重点检查相机节点。"))
    problems = _contains_problem(diag_errors, ["ERROR", "Traceback", "Exception", "failed", "No such file", "denied"])
    if problems:
        findings.append(("P1", f"ROS 最近日志包含异常关键词: {', '.join(sorted(set(problems)))}。"))

    if findings:
        for level, text in findings:
            lines.append(f"- [{level}] {text}")
    else:
        lines.append("- 未从基础规则中发现明确 P1/P2 异常。")
    lines.append("")

    lines.append("## 3. 环境摘要")
    lines.append("")
    for name, text in [
        ("ROS 环境", diag_env),
        ("USB 设备", diag_usb),
        ("设备节点", diag_dev),
    ]:
        lines.append(f"### {name}")
        lines.append("")
        snippet = text.strip()[:3000] if text else "未采集到。"
        lines.append("```text")
        lines.append(snippet)
        lines.append("```")
        lines.append("")

    if baseline_pkg:
        with tarfile.open(baseline_pkg, "r:gz") as base_tar:
            base_meta = _meta(base_tar)
            base_hashes = _read_all_hashes(base_tar)
        lines.append("## 4. 和黄金基线的文件 Hash 差异")
        lines.append("")
        if base_meta:
            lines.append("### 基线身份")
            for key in ["model_id", "host_id", "timestamp", "rootfs_mode", "expected_ros", "expected_workspace"]:
                if key in base_meta:
                    lines.append(f"- {key}: `{base_meta[key]}`")
            lines.append("")

        diff_total = 0
        for hash_name in sorted(set(base_hashes) | set(diag_hashes)):
            base_entries = base_hashes.get(hash_name, {})
            diag_entries = diag_hashes.get(hash_name, {})
            changed = []
            missing = []
            new = []
            for path, base_hash in base_entries.items():
                diag_hash = diag_entries.get(path)
                if diag_hash is None:
                    missing.append(path)
                elif diag_hash != base_hash:
                    changed.append(path)
            for path in diag_entries:
                if path not in base_entries:
                    new.append(path)
            count = len(changed) + len(missing) + len(new)
            if count == 0:
                continue
            diff_total += count
            lines.append(f"### {hash_name}")
            lines.append(f"- changed: {len(changed)}")
            lines.append(f"- missing: {len(missing)}")
            lines.append(f"- new: {len(new)}")
            for label, items in [("changed", changed), ("missing", missing), ("new", new)]:
                for item in items[:30]:
                    lines.append(f"- {label}: `{item}`")
            lines.append("")

        if diff_total == 0:
            lines.append("- 未发现 hash 差异，或两个包没有可对比 hash。")
            lines.append("")
    else:
        lines.append("## 4. 和黄金基线的文件 Hash 差异")
        lines.append("")
        lines.append("- 未选择黄金基线包，跳过文件 hash 对比。")
        lines.append("")

    lines.append("## 5. 建议")
    lines.append("")
    lines.append("- 如果设备节点缺失但源码/配置无明显变化，优先检查硬件接线、USB 枚举、供电和 udev。")
    lines.append("- 如果 launch/yaml/service/udev/hash 与基线差异明显，优先判断为软件配置或客户二次开发影响。")
    lines.append("- 如果 ROS master、start_app_node、核心 topic 同时异常，建议先恢复启动链路，再判断是否需要重刷镜像。")

    report.write_text("\n".join(lines), encoding="utf-8")
    return report

