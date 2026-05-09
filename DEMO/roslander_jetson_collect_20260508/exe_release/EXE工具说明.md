# RosLander Tkinter EXE 工具说明

本目录新增三个独立 GUI 工具，均为 Tkinter 实现，目标是打包成开包即用的 Windows exe。

## 1. 三个独立 EXE

```text
RosLander_collect_diagnostic.exe
RosLander_collect_baseline.exe
RosLander_analyze.exe
```

用途：

- `RosLander_collect_diagnostic.exe`：给客户问题机器采集诊断包，输出到 `diagnostic_packages/`。
- `RosLander_collect_baseline.exe`：只给功能正常工程机/样机采集黄金基线，输出到 `baseline_packages/`。
- `RosLander_analyze.exe`：选择客户诊断包和黄金基线包，生成中文 Markdown 分析报告，输出到 `analysis_output/`。

## 2. 为什么基线采集单独成 EXE

基线包和客户故障包必须严格分开：

- 基线包用于代表“正常机器状态”。
- 客户诊断包用于代表“故障现场状态”。
- 如果混用，后续对比结论会失真。

因此基线采集单独做成 `RosLander_collect_baseline.exe`，默认输出目录也是独立的 `baseline_packages/`。

## 3. 打包方法

在当前目录双击：

```text
双击打包EXE.bat
```

或运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_exe.ps1
```

打包完成后生成：

```text
exe_release/
  RosLander_collect_diagnostic.exe
  RosLander_collect_baseline.exe
  RosLander_analyze.exe
  README.txt
```

## 4. 注意事项

- 采集工具仍然只执行只读脚本，不修改系统、不重启服务、不控制机器人运动。
- exe 内置 `scripts/robot-support-roslander-collect.sh`，不需要客户手动复制脚本。
- 如果杀毒软件拦截 PyInstaller 生成的单文件 exe，需要加入公司内部白名单。
- 首次运行时单文件 exe 会自解压，启动慢几秒是正常现象。
