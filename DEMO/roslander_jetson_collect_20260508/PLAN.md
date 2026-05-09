# RosLander Diagnostic Baseline Plan

## Current Findings

The inspected RosLander image is a Jetson Ubuntu root filesystem, not a Docker based ROS runtime.

Runtime pattern:

- ROS version: ROS1 melodic
- Main user: `ubuntu`
- Main workspace: `/home/ubuntu/ros_ws`
- Extra workspace: `/home/ubuntu/experiment_ws`
- Main shell environment: `/home/ubuntu/ros_ws/.zshrc`, `/home/ubuntu/ros_ws/.robotrc`, `/home/ubuntu/ros_ws/.typerc`
- Main autostart service: `/etc/systemd/system/start_app_node.service`
- Main startup command: `/bin/zsh /home/ubuntu/ros_ws/src/bringup/scripts/source_env.bash roslaunch bringup bringup.launch`

Observed baseline identity:

- `VERSION=|V1.0.14|2026-03-23|`
- `LIDAR_TYPE=S2L`
- `DEPTH_CAMERA_TYPE=Gemini&AstraProPlus`
- `MACHINE_TYPE=ROSLanderMecanum`
- `ROBOT_HOST=robot_1`
- `ROBOT_MASTER=robot_1`

## High Value Diagnostic Checks

P0 startup checks:

- `start_app_node.service` exists, enabled, and not failed.
- `/home/ubuntu/ros_ws/src/bringup/scripts/source_env.bash` exists and can source ROS melodic and `ros_ws/devel`.
- `roslaunch bringup bringup.launch` can resolve packages.
- ROS master is reachable.

P1 hardware checks:

- Controller board symlink `/dev/rrc` exists.
- Lidar symlink `/dev/lidar` or `/dev/ydlidar` exists.
- Joystick `/dev/input/js0` exists when handle control is needed.
- Orbbec camera USB device is visible in `lsusb`.
- ROS topics exist and publish:
  - `/robot_1/scan` or `/scan`
  - `/robot_1/scan_raw` or `/scan_raw`
  - `/robot_1/odom`
  - `/robot_1/imu`
  - `/robot_1/astra_camera/rgb/image_raw`
  - `/robot_1/gemini_camera/rgb/image_raw`

P1 ROS graph checks:

- `rosnode list` includes controller, camera, app, rosbridge, joystick, and startup nodes after boot.
- `rostopic hz` on scan, odom, imu, and camera topics produces data.
- `/tf` contains map/odom/base/lidar/camera transforms during SLAM.

P2 configuration checks:

- `/home/ubuntu/ros_ws/.typerc` has expected model fields.
- `/etc/udev/rules.d/lidar.rules` exists.
- `/etc/udev/rules.d/99-ttyACM0.rules` exists.
- `/etc/udev/rules.d/99-obsensor-libusb.rules` exists.
- `/home/ubuntu/wifi_manager/wifi_conf.py` exists.
- `/etc/NetworkManager/NetworkManager.conf` has wlan0 unmanaged if AP mode is expected.

## Collector Scope

The first deliverable is `scripts/robot-support-roslander-collect.sh`.

It collects:

- Host/system information.
- systemd service status and recent journal.
- Device listings and selected `udevadm` info.
- ROS graph and topic evidence.
- Recent ROS error logs.
- Important source/config file copies.
- Directory structures for source and config paths.
- SHA256 hashes of key source/config files.

The script also supports offline rootfs mode:

```bash
export ROSLANDER_ROOTFS=/media/USER/ROOTFS_UUID
./scripts/robot-support-roslander-collect.sh
```

Offline mode is for mounted image inspection. Runtime commands are skipped because the host is not the robot environment.

## Next Step

After a clean real robot package is collected, create:

- `baseline_expected.json`
- `doctor` analysis script
- reset image decision rules
- known issue signatures for lidar, camera, controller board, joystick, WiFi, ROS launch, and SLAM
