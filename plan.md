# LanderPi Pro 远程诊断工程计划

## 1. 背景与目标

公司有多种机器人型号，客户现场问题来源复杂，包括：

- 组装错误：线序、接口、雷达/相机/扩展板连接错误。
- 系统配置被改：网络、udev、Docker、ROS 环境变量、启动服务。
- 二次开发破坏环境：源码、依赖、launch 文件、模型文件、配置文件被改。
- 硬件异常：雷达、相机、手柄、控制板、电池、电机、舵机、IMU 等不可用。

目标是建立一个面向技术支持的标准诊断体系：

1. 客户可在联网环境下授权诊断。
2. 技术支持不依赖截图和零散日志，能拿到结构化诊断包。
3. 每个型号有一台功能正常的工程机作为黄金基线。
4. AI 读取结构化结果后给出归因、优先级、修复建议和是否需要重刷镜像。
5. 后续可扩展到远程接入、自动修复、OTA、恢复镜像和多型号管理。

第一阶段不做完整远程控制平台，先实现：

```bash
robot-support collect
robot-support doctor
```

## 2. 总体架构

```text
客户机器人
  |
  | robot-support collect
  v
诊断包 diagnostics.tar.gz
  |
  | 上传 / 发给技术支持 / 后台接收
  v
诊断分析器
  |
  | 对比型号黄金基线
  v
AI 生成结论
  |
  +--> 硬件/接线问题
  +--> 软件/配置问题
  +--> 用户二开风险
  +--> 可自动修复
  +--> 建议重置镜像
```

长期架构：

```text
远程接入通道
  Tailscale / WireGuard / Husarnet

标准化诊断包
  robot-support collect / doctor

黄金基线与自动修复
  manifest + file hashes + expected ROS graph + repair whitelist
```

## 3. 项目目录建议

建议新增独立目录，不直接混入业务 ROS 包：

```text
tools/robot_support/
  README.md
  pyproject.toml
  robot_support/
    __init__.py
    cli.py
    collect.py
    doctor.py
    baseline.py
    report.py
    repair.py
    shell.py
    checks/
      __init__.py
      system.py
      docker.py
      ros.py
      hardware.py
      lidar.py
      camera.py
      slam.py
      joystick.py
      controller.py
      power.py
      network.py
      files.py
  baselines/
    landerpi-pro-rpi5/
      baseline_index.json
      expected_runtime.json
      manifest.json
      summary.md
      host/
      container/
      hashes/
      structures/
      config_templates/
    landerpi-pro-rpi5_20260507_104541.zip
  scripts/
    install_robot_support.sh
    make_baseline.sh
    collect_on_robot.sh
```

机器人端安装后提供命令：

```bash
robot-support collect
robot-support doctor
robot-support baseline create
robot-support baseline diff diagnostics.json
robot-support baseline diff diagnostics.tar.gz --baseline baselines/landerpi-pro-rpi5_20260507_104541.zip
```

## 4. 第一阶段命令设计

### 4.1 robot-support collect

只读采集，不修改系统，不重启服务，不控制电机/舵机。

输出：

```text
diagnostics/
  diagnostics.json
  summary.txt
  logs/
  configs/
  hashes/
  ros/
  hardware/
diagnostics.tar.gz
```

命令示例：

```bash
robot-support collect --model landerpi-pro-rpi5
```

需要采集：

- 系统信息：主机名、系统版本、内核、架构、CPU、内存、磁盘、温度、电压。
- Docker：容器列表、`MentorPi` 状态、镜像、挂载、privileged、`/dev` 映射。
- ROS 环境：`ROS_DISTRO`、`ROS_DOMAIN_ID`、`.robotrc`、`.typerc`、工作空间。
- ROS 图：node list、topic list、service list、关键 topic hz。
- 硬件设备：`/dev/rrc`、`/dev/ldlidar`、`/dev/ttyUSB*`、`/dev/input/js0`、相机 USB。
- 日志：bringup、lidar、camera、controller、slam、Docker 容器最近日志。
- 配置文件 hash：launch、udev、网络配置、关键 yaml、模型文件。
- 源码状态：关键目录文件 hash、是否和基线不同。

### 4.2 robot-support doctor

本地输出诊断结论，适合客户直接复制给技术支持。

第一版必须支持读取已采集的黄金基线包：

```bash
robot-support doctor \
  --diagnostics diagnostics.tar.gz \
  --baseline baselines/landerpi-pro-rpi5_20260507_104541.zip
```

诊断逻辑先不依赖大模型，按规则输出：

```text
1. 读取 baseline/expected_runtime.json，获得期望环境、设备、节点、话题频率阈值。
2. 读取 baseline/hashes/*.txt，获得关键文件和源码 hash。
3. 读取客户 diagnostics.json 和客户 hash/topic 结果。
4. 对比设备节点、Docker 配置、ROS 环境、关键 topic hz、关键文件 hash。
5. 生成 P0/P1/P2/P3 结论和是否建议重刷镜像。
```

示例输出：

```text
[P1] 雷达不可用
证据：
  /dev/ldlidar 不存在
  LD19 节点启动失败：serial is not open:/dev/ldlidar
判断：
  不是 SLAM 算法问题，优先检查 USB 识别、udev 规则或 Docker 设备映射。
下一步：
  检查 /dev/ttyUSB* 和 dmesg USB 枚举日志。
```

### 4.3 robot-support baseline create

在功能正常工程机上执行，生成黄金基线。

```bash
robot-support baseline create --model landerpi-pro-rpi5
```

基线内容：

- 机器型号和版本。
- Docker 容器配置。
- `.typerc` 关键环境变量。
- 关键设备节点和软链接。
- `lsusb` 设备列表。
- ROS 节点、话题、服务。
- 关键话题频率，例如 `/scan_raw`、相机图像、IMU、odom。
- 关键文件 hash。
- udev 规则。
- launch 参数。

当前已经采集到一份可用于第一版脚本开发的黄金基线：

```text
baselines/landerpi-pro-rpi5_20260507_104541/
baselines/landerpi-pro-rpi5_20260507_104541.zip
SHA256: 86B1CFB4ACACCD4E78339BACE764879F32C941921A1DE3967F50237FAC376F52
```

## 5. 诊断 JSON 结构

AI 不直接读取散乱日志，而是优先读取结构化 JSON。

```json
{
  "schema_version": "1.0",
  "model": "landerpi-pro-rpi5",
  "timestamp": "2026-05-07T10:00:00+08:00",
  "environment": {
    "host_os": "Debian GNU/Linux",
    "kernel": "6.6.20+rpt-rpi-2712",
    "arch": "aarch64",
    "ros_distro": "humble",
    "docker_container": "MentorPi"
  },
  "checks": [
    {
      "id": "lidar.device.ldlidar",
      "title": "/dev/ldlidar exists",
      "status": "fail",
      "severity": "P1",
      "evidence": "/dev/ldlidar: No such file or directory",
      "suggestion": "检查雷达 USB 识别、udev 规则或 Docker /dev 映射",
      "repairable": false
    }
  ],
  "hardware": {
    "lidar": {
      "dev_ldlidar": false,
      "tty_usb": [],
      "scan_raw_hz": 0
    },
    "camera": {
      "type": "aurora",
      "rgb_topic_hz": 6.5
    }
  },
  "changed_files": [],
  "recommendation": {
    "category": "software_or_connection",
    "reset_image": false,
    "next_action": "collect_host_usb_info"
  }
}
```

状态枚举：

```text
pass      正常
warn      有风险但不一定导致故障
fail      已确认异常
unknown   信息不足
skip      当前型号不适用
```

优先级：

```text
P0  机器人核心系统无法启动
P1  关键功能不可用，例如雷达、相机、控制板
P2  配置异常，可修复或有替代路径
P3  用户二开改动、版本差异、潜在风险
```

## 6. LanderPi Pro 重点检查项

### 6.1 系统与 Docker

检查命令：

```bash
hostname
uname -a
cat /etc/os-release
df -h
free -h
docker ps
docker inspect MentorPi
```

判断：

- `MentorPi` 不存在或未运行：P0。
- 容器不是 `privileged` 且没有正确挂载 `/dev`：P1。
- 宿主机看到硬件但容器看不到：Docker 设备映射问题。

### 6.2 ROS 环境

容器内检查：

```bash
source /home/ubuntu/ros2_ws/.robotrc
echo $LIDAR_TYPE
echo $DEPTH_CAMERA_TYPE
echo $MACHINE_TYPE
echo $ROS_DOMAIN_ID
ros2 node list
ros2 topic list
```

关键环境：

```text
ROS_DISTRO=humble
ROS_DOMAIN_ID=0
LIDAR_TYPE=MS200
DEPTH_CAMERA_TYPE=aurora
MACHINE_TYPE=LanderPi_Mecanum
```

### 6.3 雷达

源码中雷达启动依赖 `/dev/ldlidar`。

正常基线：

```text
/dev/ldlidar -> ttyUSB0
/LD19 节点存在
/scan_raw 约 10Hz
/scan_raw header.frame_id = lidar_frame
```

检查命令：

```bash
ls -l /dev/ldlidar /dev/lidar /dev/ttyUSB* /dev/serial/by-id/* 2>/dev/null || true
ros2 node list | grep -E "LD19|scan"
ros2 topic list | grep scan
timeout 8 ros2 topic hz /scan_raw || true
timeout 5 ros2 topic echo --once /scan_raw --field header || true
```

判断规则：

- `/dev/ldlidar` 不存在，`/dev/ttyUSB*` 也不存在：硬件连接、雷达供电、USB 识别或 Docker 设备映射。
- `/dev/ttyUSB0` 存在，但 `/dev/ldlidar` 不存在：udev 规则或软链接问题。
- `/dev/ldlidar` 存在，但节点报 serial open fail：权限、设备占用、错误串口。
- `/scan_raw` 有 10Hz，但 SLAM 报错：继续检查 TF、odom、slam_toolbox。

### 6.4 相机

当前 LanderPi Pro 基线使用 Aurora 深度相机。

正常话题：

```text
/ascamera/camera_publisher/rgb0/image
/ascamera/camera_publisher/rgb0/camera_info
/ascamera/camera_publisher/depth0/image_raw
/ascamera/camera_publisher/depth0/points
```

检查命令：

```bash
echo $DEPTH_CAMERA_TYPE
ros2 node list | grep -E "aurora|camera"
ros2 topic list | grep -E "ascamera|aurora|image|points"
timeout 8 ros2 topic hz /ascamera/camera_publisher/rgb0/image || true
timeout 8 ros2 topic hz /ascamera/camera_publisher/depth0/image_raw || true
```

判断：

- 无相机节点：驱动未启动或环境变量错误。
- 有节点无图像频率：相机硬件/USB/驱动帧流问题。
- 有图像频率但 App 打不开：web_video_server、rosbridge、网络或 App 层问题。

### 6.5 SLAM 建图

正常链路：

```text
雷达 /scan_raw
里程计 /odom
TF odom -> base_link -> lidar_frame
slam_toolbox 发布 /map 和 map -> odom
RViz Fixed Frame = map
```

检查命令：

```bash
ros2 node list | grep -E "slam|LD19|robot_state|odom"
ros2 topic list | grep -E "scan_raw|map|tf|odom"
timeout 8 ros2 topic hz /scan_raw || true
timeout 8 ros2 topic hz /odom || true
timeout 5 ros2 topic echo --once /tf || true
```

判断：

- 雷达无数据：先修雷达，不查 SLAM。
- `/odom` 无数据：查控制板、IMU、odom_publisher。
- `Frame [map] does not exist`：通常是 slam_toolbox 未成功生成 map，继续看 `/scan_raw` 和 TF。

### 6.6 手柄

检查命令：

```bash
ls -l /dev/input/js0 2>/dev/null || true
ros2 node list | grep -E "joy|joystick"
ros2 topic list | grep -E "joy|cmd_vel"
timeout 8 ros2 topic echo /joy || true
timeout 8 ros2 topic echo /controller/cmd_vel || true
```

判断：

- `/dev/input/js0` 不存在：手柄接收器未识别或配对失败。
- `/joy` 有数据但 `/controller/cmd_vel` 无数据：joystick_control 映射或节点问题。
- `/controller/cmd_vel` 有数据但车不动：控制板、电机、电池、机器类型配置。

### 6.7 控制板与电源

重点检查：

```bash
ls -l /dev/rrc /dev/ttyACM* /dev/ttyUSB* 2>/dev/null || true
ros2 node list | grep -E "ros_robot_controller|controller_manager|odom"
ros2 topic list | grep -E "imu|odom|battery|controller"
```

判断：

- 控制板设备不存在：USB/串口/扩展板连接问题。
- 低电压一直报警：采集电池实测电压、控制板输入电压、阈值配置。

## 7. 文件完整性检查

第一阶段不需要 hash 全系统，只检查关键文件。

建议清单：

```text
/home/ubuntu/ros2_ws/.robotrc
/home/ubuntu/ros2_ws/.typerc
/home/ubuntu/ros2_ws/src/peripherals/launch/lidar.launch.py
/home/ubuntu/ros2_ws/src/peripherals/launch/include/ldlidar_LD19.launch.py
/home/ubuntu/ros2_ws/src/peripherals/launch/depth_camera.launch.py
/home/ubuntu/ros2_ws/src/peripherals/launch/include/aurora930.launch.py
/home/ubuntu/ros2_ws/src/slam/config/slam.yaml
/home/ubuntu/ros2_ws/src/bringup/launch/bringup.launch.py
/etc/udev/rules.d/ldlidar.rules
/etc/cyclonedds/config.xml
```

输出：

```json
{
  "path": "/home/ubuntu/ros2_ws/.typerc",
  "sha256": "...",
  "baseline_sha256": "...",
  "changed": false
}
```

## 8. 黄金基线

每个型号维护一套基线。第一版已经以 `192.168.11.120` 工程机采集了 LanderPi Pro RPi5 基线，后续诊断脚本应优先兼容这份压缩包格式。

### 8.1 已采集的 LanderPi Pro 基线包

本地文件：

```text
baselines/landerpi-pro-rpi5_20260507_104541.zip
baselines/landerpi-pro-rpi5_20260507_104541/
```

压缩包校验：

```text
SHA256: 86B1CFB4ACACCD4E78339BACE764879F32C941921A1DE3967F50237FAC376F52
```

基线来源：

```text
工程机 IP: 192.168.11.120
物理机器人: LanderPi / LanderPi_Mecanum
容器名: MentorPi
当前镜像: ros:humble
ROS_DISTRO: humble
LIDAR_TYPE: MS200
DEPTH_CAMERA_TYPE: aurora
MIC_TYPE: WonderEchoPro
VERSION: |V1.0.0|2026-04-08|
```

基线运行状态：

```text
/scan_raw: 约 9-10 Hz
/scan: 约 10 Hz
/ascamera/camera_publisher/rgb0/image: 约 11 Hz
/ascamera/camera_publisher/depth0/image_raw: 约 14 Hz
/ascamera/camera_publisher/depth0/points: 约 4-6 Hz
/odom: 约 30 Hz
/ros_robot_controller/imu_raw: 约 44 Hz
```

基线包关键文件：

```text
manifest.json
expected_runtime.json
summary.md
baseline_index.json
host/docker_inspect_MentorPi.txt
host/host_devices.txt
host/host_usb.txt
host/udev_rules.txt
container/container_identity_env.txt
container/ros_node_list.txt
container/ros_topic_list_verbose.txt
container/ros_service_list.txt
container/ros_key_topic_hz.txt
container/container_devices.txt
container/container_key_configs.txt
hashes/container_key_file_hashes.txt
hashes/container_ros2_ws_source_hashes.txt
hashes/host_key_file_hashes.txt
hashes/host_restore_material_hashes.txt
structures/container_ros2_ws_src_file_inventory.txt
structures/container_ros2_ws_src_dir_inventory.txt
structures/host_src_tar_listing.txt
```

`expected_runtime.json` 是第一版脚本的主要机器可读入口，内容包括：

```json
{
  "model": "landerpi-pro-rpi5",
  "container_name": "MentorPi",
  "expected_env": {
    "ROS_DISTRO": "humble",
    "ROS_DOMAIN_ID": "0",
    "LIDAR_TYPE": "MS200",
    "DEPTH_CAMERA_TYPE": "aurora",
    "MACHINE_TYPE": "LanderPi_Mecanum",
    "MIC_TYPE": "WonderEchoPro"
  },
  "expected_devices": {
    "lidar": "/dev/ldlidar",
    "controller": "/dev/rrc",
    "joystick": "/dev/input/js0"
  },
  "expected_topics": {
    "/scan_raw": {
      "min_hz": 8,
      "type": "sensor_msgs/msg/LaserScan",
      "frame_id": "lidar_frame"
    },
    "/ascamera/camera_publisher/rgb0/image": {
      "min_hz": 3,
      "type": "sensor_msgs/msg/Image"
    },
    "/odom": {
      "min_hz": 5,
      "type": "nav_msgs/msg/Odometry"
    }
  }
}
```

### 8.2 目标基线目录格式

后续每个型号都按同样格式维护：

```text
baselines/
  landerpi-pro-rpi5/
    baseline_index.json
    expected_runtime.json
    manifest.json
    summary.md
    host/
      docker_inspect_<container>.txt
      host_devices.txt
      host_usb.txt
      udev_rules.txt
    container/
      container_identity_env.txt
      ros_node_list.txt
      ros_topic_list_verbose.txt
      ros_key_topic_hz.txt
      container_devices.txt
      container_key_configs.txt
    hashes/
      container_key_file_hashes.txt
      container_ros2_ws_source_hashes.txt
      host_key_file_hashes.txt
    structures/
      container_ros2_ws_src_file_inventory.txt
      container_ros2_ws_src_dir_inventory.txt
    config_templates/
```

`manifest.json` 用于描述采集过程、命令列表和 Docker 基线；`expected_runtime.json` 用于诊断规则直接读取。

`manifest.json` 示例字段：

```json
{
  "model": "landerpi-pro-rpi5",
  "version": "V1.0.0",
  "os": "Raspberry Pi OS / Debian",
  "ros_distro": "humble",
  "docker_container": "MentorPi",
  "machine_type": "LanderPi_Mecanum",
  "lidar_type": "MS200",
  "depth_camera_type": "aurora"
}
```

`expected_runtime.json` 示例字段：

```json
{
  "model": "landerpi-pro-rpi5",
  "container_name": "MentorPi",
  "expected_topics": {
    "/scan_raw": {
      "type": "sensor_msgs/msg/LaserScan",
      "min_hz": 8,
      "frame_id": "lidar_frame"
    },
    "/ascamera/camera_publisher/rgb0/image": {
      "type": "sensor_msgs/msg/Image",
      "min_hz": 3
    },
    "/odom": {
      "type": "nav_msgs/msg/Odometry",
      "min_hz": 5
    }
  },
  "expected_nodes_contains": [
    "/LD19",
    "/aurora/aurora",
    "/ros_robot_controller",
    "/odom_publisher"
  ],
  "docker_restore_candidate_image": "mentorpi:new"
}
```

### 8.3 第一版基线对比规则

第一版 `doctor` 的 diff 不需要复杂算法，按以下顺序输出结论：

```text
1. 容器存在性
   - 宿主机 docker 是否可用
   - MentorPi 容器是否存在、是否运行
   - 容器名是否被改

2. Docker 配置差异
   - network 是否 host
   - privileged 是否 true
   - /dev:/dev 是否挂载
   - restart policy 是否 always

3. ROS 环境差异
   - ROS_DISTRO 是否 humble
   - LIDAR_TYPE 是否 MS200
   - DEPTH_CAMERA_TYPE 是否 aurora
   - MACHINE_TYPE 是否 LanderPi_Mecanum

4. 硬件设备差异
   - /dev/ldlidar 是否存在
   - /dev/rrc 是否存在
   - /dev/input/js0 是否存在
   - /dev/ttyUSB* 和 /dev/serial/by-id/* 是否正常

5. ROS 图差异
   - expected_nodes_contains 是否都在 ros2 node list 中
   - expected_topics 是否都存在
   - 关键 topic hz 是否达到 min_hz

6. 文件完整性差异
   - container_key_file_hashes 是否匹配
   - ROS 源码 hash 差异数量
   - 关键 launch/yaml/env 文件是否被改
```

输出示例：

```json
{
  "baseline": "landerpi-pro-rpi5_20260507_104541",
  "baseline_sha256": "86B1CFB4ACACCD4E78339BACE764879F32C941921A1DE3967F50237FAC376F52",
  "diff": {
    "docker": {
      "status": "pass"
    },
    "devices": {
      "status": "fail",
      "missing": ["/dev/ldlidar"]
    },
    "topics": {
      "status": "fail",
      "below_threshold": ["/scan_raw"]
    },
    "files": {
      "status": "warn",
      "changed_key_files": []
    }
  }
}
```

## 9. 自动修复策略

自动修复必须白名单化。

允许默认执行：

- 重新采集日志。
- 检查文件 hash。
- 检查 topic hz。
- 只读读取配置。

需要客户确认：

- 恢复单个配置文件模板。
- 创建 `/dev/ldlidar` 临时软链接。
- 重启 ROS bringup。
- 重启 Docker 容器。
- 重启网络服务。

禁止默认执行：

- 删除用户目录。
- 格式化磁盘。
- 系统大版本升级。
- 覆盖整个源码目录。
- 修改网络导致断连。
- 控制电机、舵机、机械臂运动。

可修复问题示例：

```text
P2: /dev/ttyUSB0 存在但 /dev/ldlidar 不存在
修复建议: sudo ln -sf /dev/ttyUSB0 /dev/ldlidar
是否自动执行: 需要确认

P2: .typerc 中 DEPTH_CAMERA_TYPE 被改错
修复建议: 恢复为 aurora
是否自动执行: 需要确认
```

## 10. 是否建议重置镜像的判断

建议重置镜像：

- Docker 容器、ROS 安装、工作空间大面积缺失。
- 多个关键文件 hash 异常，且客户无法说明修改内容。
- Python/ROS 依赖被大量破坏。
- 客户二次开发覆盖了原厂程序，且无备份。
- 单项修复预计超过 30 分钟。
- 硬件在黄金机正常，客户机软件环境明显混乱。

不建议重置镜像：

- 单个设备节点缺失。
- 单个配置文件错误。
- 单个 launch 参数错误。
- udev 规则缺失。
- App 问题但 ROS 话题正常。
- 明确是接线、供电、USB 识别问题。

输出字段：

```json
{
  "reset_image": false,
  "reason": "Only /dev/ldlidar alias is missing; hardware ttyUSB0 is visible.",
  "estimated_manual_fix_minutes": 5
}
```

## 11. 远程接入方案

短期推荐：

```text
Tailscale + robot-support collect
```

原则：

- 默认关闭远程接入。
- 客户主动开启诊断会话。
- 会话有时效。
- 默认只读。
- 写操作必须确认。
- 所有命令记录日志。

命令设计：

```bash
robot-support session start
robot-support session status
robot-support session stop
```

会话信息：

```text
session_id
start_time
expire_time
support_operator
readonly=true
```

中期可以接入 Web 后台：

```text
客户提交诊断包
后台匹配型号基线
自动 diff
AI 生成结论
技术支持确认修复路径
```

## 12. 黄金容器恢复命令验证

LanderPi Pro 的产品型号和容器名需要区分：

```text
物理机器人型号：LanderPi / LanderPi_Mecanum
Docker 容器名：MentorPi
Docker 镜像名：建议使用 mentorpi:new 或 landerpi-pro-rpi5:golden-YYYYMMDD
基础 ROS 发行版：ROS 2 Humble
```

后续诊断脚本需要验证候选恢复命令是否适合当前机器，而不是直接执行 `docker run`。

候选恢复命令：

```bash
docker run -d -it \
  --name MentorPi \
  --network=host \
  --privileged \
  --restart=always \
  -e DISPLAY=:0 \
  -e LIBGL_ALWAYS_SOFTWARE=1 \
  -e PULSE_SERVER=unix:/run/user/1000/pulse/native \
  -e XAUTHORITY=$XAUTH \
  -v $XAUTH:$XAUTH \
  -v /dev:/dev \
  -v /tmp/.X11-unix:/tmp/.X11-unix \
  -v /run/user/1000/pulse:/run/user/1000/pulse \
  -v /var/lib/dbus:/var/lib/dbus \
  -v /etc/machine-id:/etc/machine-id \
  -v /home/pi/docker/tmp:/home/ubuntu/shared \
  mentorpi:new \
  tail -f /dev/null
```

### 12.1 诊断脚本需要验证的前置条件

在宿主机执行，不能在容器内执行：

```bash
command -v docker
docker ps -a
docker images
docker image inspect mentorpi:new
test -e /dev
test -d /tmp/.X11-unix
test -d /run/user/1000/pulse
test -S /run/user/1000/pulse/native
test -d /home/pi/docker/tmp
echo "$DISPLAY"
echo "$XAUTH"
test -n "$XAUTH" && test -f "$XAUTH"
```

判断规则：

- `docker` 命令不存在：当前可能在容器内，或宿主机 Docker 未安装。
- `mentorpi:new` 镜像不存在：不能执行恢复命令，需要先 `docker load` 或 `docker pull`。
- 已存在 `MentorPi` 容器：不能直接创建同名容器，需要先备份/重命名旧容器。
- `$XAUTH` 为空：`-e XAUTHORITY=$XAUTH -v $XAUTH:$XAUTH` 会生成无效参数，应改用当前工程机实际配置或跳过 XAUTH。
- `/run/user/1000/pulse/native` 不存在：音频挂载不可用，但不一定影响 ROS 基础功能。
- `/home/pi/docker/tmp` 不存在：共享目录挂载失败，容器内 `/home/ubuntu/shared` 不可用。

### 12.2 和当前工程机基线的差异

当前工程机 `192.168.11.120` 的 `MentorPi` 容器基线来自 `docker inspect MentorPi`：

```text
Image: ros:humble
Cmd: tail -f /dev/null
NetworkMode: host
RestartPolicy: always
Privileged: true
Binds:
  /dev:/dev
  /tmp/.X11-unix:/tmp/.X11-unix
  /run/user/1000/pulse:/run/user/1000/pulse
  /etc/machine-id:/etc/machine-id
  /var/lib/dbus:/var/lib/dbus
Env:
  PULSE_SERVER=unix:/run/user/1000/pulse/native
  LIBGL_ALWAYS_SOFTWARE=1
  DISPLAY=:0
```

候选命令相比当前工程机多了：

```text
-e XAUTHORITY=$XAUTH
-v $XAUTH:$XAUTH
-v /home/pi/docker/tmp:/home/ubuntu/shared
镜像从 ros:humble 改为 mentorpi:new
```

诊断脚本需要把这些差异写入 `diagnostics.json`：

```json
{
  "docker_restore_candidate": {
    "image": "mentorpi:new",
    "container_name": "MentorPi",
    "valid": false,
    "blocking_reasons": [
      "image mentorpi:new not found",
      "XAUTH is empty",
      "container MentorPi already exists"
    ],
    "warnings": [
      "candidate command differs from current baseline binds"
    ]
  }
}
```

### 12.3 推荐的安全恢复流程

恢复容器属于写操作，必须客户确认后执行。

安全流程：

```bash
# 1. 确认在宿主机，不在容器内
test ! -f /.dockerenv

# 2. 确认镜像存在
docker image inspect mentorpi:new

# 3. 备份旧容器名，不直接删除
docker stop MentorPi
docker rename MentorPi MentorPi_bak_$(date +%Y%m%d_%H%M%S)

# 4. 创建新容器
docker run ...

# 5. 重启 ROS 自启动服务
sudo systemctl restart sync_typerc.service
sudo systemctl restart start_app_node.service

# 6. 验证 ROS 基础功能
docker exec -u ubuntu MentorPi bash -lc '
cd /home/ubuntu
source /home/ubuntu/ros2_ws/.robotrc
ros2 node list
timeout 8 ros2 topic hz /scan_raw || true
timeout 8 ros2 topic hz /ascamera/camera_publisher/rgb0/image || true
'
```

第一版 `robot-support doctor` 只做验证和生成恢复建议，不自动执行恢复。

## 13. 真机调试实施步骤

当前正常工程机基线已经采集完成，后续实施重点从“采集基线”切换为“复用基线包开发诊断脚本”。

### Step 1: 固定第一版基线输入

第一版脚本默认使用：

```text
baselines/landerpi-pro-rpi5_20260507_104541.zip
```

启动时先解压到临时目录，读取：

```text
baseline_index.json
expected_runtime.json
manifest.json
hashes/container_key_file_hashes.txt
hashes/container_ros2_ws_source_hashes.txt
host/docker_inspect_MentorPi.txt
container/ros_key_topic_hz.txt
container/ros_node_list.txt
container/ros_topic_list_verbose.txt
```

如果没有传入 `--baseline`，默认查找：

```text
baselines/latest_landerpi_baseline_index.json
```

### Step 2: 固化第一版 collect

实现只读采集：

- `system.py`
- `docker.py`
- `ros.py`
- `hardware.py`
- `lidar.py`
- `camera.py`
- `slam.py`
- `files.py`

采集输出必须尽量和黄金基线目录同构：

```text
diagnostics/
  manifest.json
  diagnostics.json
  expected_runtime_observed.json
  host/
  container/
  hashes/
  structures/
  summary.txt
diagnostics.tar.gz
```

第一版最小必需文件：

```text
host/docker_ps_images.txt
host/docker_inspect_MentorPi.txt
host/host_devices.txt
host/host_usb.txt
host/udev_rules.txt
container/container_identity_env.txt
container/ros_node_list.txt
container/ros_topic_list_verbose.txt
container/ros_key_topic_hz.txt
container/container_devices.txt
hashes/container_key_file_hashes.txt
hashes/container_ros2_ws_source_hashes.txt
```

### Step 3: 固化第一版 doctor

先写规则，不接 AI：

```text
load baseline expected_runtime.json
load customer diagnostics.json
load baseline hashes
load customer hashes

if docker command missing:
  P0 docker.unavailable

if MentorPi missing or stopped:
  P0 docker.container

if /dev/ldlidar missing and /scan_raw below min_hz:
  P1 lidar.device

if /dev/ttyUSB0 exists but /dev/ldlidar missing:
  P2 lidar.udev_alias

if rgb topic hz >= baseline min_hz and App camera fail:
  P2 app.web_video_server_or_network

if /scan_raw hz >= baseline min_hz and map missing:
  P1 slam.tf_or_odom

if key file hash differs:
  P2/P3 files.changed
```

### Step 4: 加入 AI 总结

AI 输入：

- `diagnostics.json`
- `summary.txt`
- `baseline_diff.json`
- `expected_runtime.json`
- 最近错误日志摘要

AI 输出：

- 技术支持版结论。
- 客户可读回复。
- 下一步命令。
- 是否建议重刷。

## 14. 第一版交付物

第一版完成标准：

- 可以读取 `baselines/landerpi-pro-rpi5_20260507_104541.zip`。
- 可以在任意 LanderPi Pro 客户机上生成 `diagnostics.tar.gz`。
- 可以在雷达异常客户机上自动识别 `/dev/ldlidar` 缺失。
- 可以识别 Docker 容器缺失、容器停止、当前在容器内导致无法使用 Docker 的情况。
- 可以识别关键 ROS 环境变量、关键话题频率、关键文件 hash 与黄金基线差异。
- 可以输出中文结论和下一步命令。
- 可以生成 `baseline_diff.json`。
- 全部采集命令只读，不会让机器人运动。

交付文件：

```text
tools/robot_support/
  robot_support/
  baselines/
    landerpi-pro-rpi5_20260507_104541.zip
    latest_landerpi_baseline_index.json
  README.md
  pyproject.toml
baselines/landerpi-pro-rpi5_20260507_104541.zip
baselines/latest_landerpi_baseline_index.json
plan.md
```

## 15. 后续扩展

- 支持 SpiderPi、MentorPi、ArmPi、Tank、Acker、Mecanum 等不同型号。
- 接入 Foxglove/MCAP，用于远程回放 ROS 数据。
- 接入 Tailscale 临时授权。
- 支持白名单自动修复。
- 支持 OTA 和恢复镜像。
- 支持 Web 后台管理诊断包、基线和维修记录。
