RosLander Jetson Diagnostics Collect Package
============================================

Purpose
-------
Collect one read-only diagnostic package from a RosLander Jetson robot.
The output is a single .tar.gz file in:

  diagnostic_packages/

Give that .tar.gz file to technical support for analysis.

Golden baseline collection
--------------------------
Use this only on a known-good engineering robot:

   双击采集黄金基线包.bat

Tkinter EXE target:

   RosLander_collect_baseline.exe

The output is saved in:

   baseline_packages/

Keep customer/fault packages in `diagnostic_packages/` and known-good packages
in `baseline_packages/`.

Run on a real robot
-------------------
Windows helper:

Recommended:

1. Double click `双击运行采集诊断包.bat`.
2. Enter robot IP, SSH account, and SSH password.
3. Leave rootfs path empty for a real robot.

Tkinter EXE target:

   RosLander_collect_diagnostic.exe

Analysis EXE target:

   RosLander_analyze.exe

Build EXE:

   双击打包EXE.bat

PowerShell:

If PowerShell blocks `.ps1` scripts, run:

   powershell -NoProfile -ExecutionPolicy Bypass -File .\采集诊断包.ps1

Or run:

   .\采集诊断包.ps1

Python direct:

   python .\fetch_roslander_diagnostics.py --host ROBOT_IP --user ubuntu --password ubuntu --script .\scripts\robot-support-roslander-collect.sh --out-dir .\diagnostic_packages

Linux direct run:

1. Copy this package folder to the robot.
2. Open a terminal in this package folder.
3. Run:

   chmod +x scripts/robot-support-roslander-collect.sh
   ./scripts/robot-support-roslander-collect.sh

Offline image/rootfs mode
-------------------------
Windows helper:

Run .\采集诊断包.ps1 and enter the rootfs mount path when prompted.

If the robot root filesystem is mounted on an Ubuntu PC, run:

   export ROSLANDER_ROOTFS=/media/USER/ROOTFS_UUID
   chmod +x scripts/robot-support-roslander-collect.sh
   ./scripts/robot-support-roslander-collect.sh

In offline mode, runtime ROS/device/service commands are skipped. The package
still includes source tree, important configs, hashes, udev rules, startup
services, and network config evidence.

Expected RosLander baseline found from image inspection
------------------------------------------------------
- OS family: Jetson Ubuntu
- ROS: ROS1 melodic
- Main workspace: /home/ubuntu/ros_ws
- Extra workspace: /home/ubuntu/experiment_ws
- Autostart service: start_app_node.service
- Autostart launch: roslaunch bringup bringup.launch
- Version config: /home/ubuntu/ros_ws/.typerc
- Baseline version observed: |V1.0.14|2026-03-23|
- Machine type observed: ROSLanderMecanum
- Lidar type observed: S2L
- Depth camera type observed: Gemini&AstraProPlus
- Key device symlinks: /dev/rrc, /dev/lidar, /dev/input/js0

Safety
------
This script is read-only. It does not stop services, restart services, write
system configuration, move motors, or control servos.
