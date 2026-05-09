#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_DIR="$PACKAGE_DIR/diagnostic_packages"
ROOTFS="${ROSLANDER_ROOTFS:-}"
MODEL_ID="roslander-jetson"
HOST_ID="$(hostname 2>/dev/null || echo unknown)"
TS="$(date +%Y%m%d_%H%M%S)"
WORK_DIR="$(mktemp -d "/tmp/robot-support-roslander-${HOST_ID}-${TS}.XXXXXX")"
PKG_NAME="robot-support-${MODEL_ID}-${HOST_ID}-${TS}"
PKG_DIR="$WORK_DIR/$PKG_NAME"

mkdir -p "$OUT_DIR" "$PKG_DIR"/{host,runtime,ros,logs,configs,structures,hashes,devices,services}

log() {
  printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

safe_name() {
  printf '%s' "$1" | sed 's#^/##; s#[/ ]#__#g; s#[^A-Za-z0-9._=-]#_#g'
}

root_path() {
  if [ -n "$ROOTFS" ]; then
    printf '%s%s' "$ROOTFS" "$1"
  else
    printf '%s' "$1"
  fi
}

run_cmd() {
  local out="$1"
  shift
  {
    printf '$ %s\n\n' "$*"
    if command -v timeout >/dev/null 2>&1; then
      timeout 12 "$@" 2>&1
    else
      "$@" 2>&1
    fi
  } > "$PKG_DIR/$out" 2>&1 || true
}

run_shell() {
  local out="$1"
  local cmd="$2"
  {
    printf '$ %s\n\n' "$cmd"
    if command -v timeout >/dev/null 2>&1; then
      timeout 18 bash -lc "$cmd" 2>&1
    else
      bash -lc "$cmd" 2>&1
    fi
  } > "$PKG_DIR/$out" 2>&1 || true
}

copy_file() {
  local src="$1"
  local real_src
  real_src="$(root_path "$src")"
  if [ -f "$real_src" ] || [ -L "$real_src" ]; then
    cp -a "$real_src" "$PKG_DIR/configs/$(safe_name "$src")" 2>/dev/null || true
  fi
}

tree_dir() {
  local src="$1"
  local real_src
  real_src="$(root_path "$src")"
  if [ -d "$real_src" ]; then
    find "$real_src" -maxdepth 4 -printf '%M %u %g %s %TY-%Tm-%Td %TH:%TM %p\n' \
      > "$PKG_DIR/structures/$(safe_name "$src").txt" 2>&1 || true
  else
    printf 'MISSING: %s\n' "$src" > "$PKG_DIR/structures/$(safe_name "$src").txt"
  fi
}

hash_selected_tree() {
  local src="$1"
  local real_src
  real_src="$(root_path "$src")"
  local out="$PKG_DIR/hashes/$(safe_name "$src").sha256"
  if [ ! -d "$real_src" ]; then
    printf 'MISSING: %s\n' "$src" > "$out"
    return
  fi
  (
    cd "$real_src" || exit 0
    find . \
      \( -path '*/.git/*' -o -path '*/build/*' -o -path '*/devel/*' -o -path '*/install/*' -o -path '*/__pycache__/*' -o -path '*/logs/*' \) -prune -o \
      -type f \( \
        -name '*.py' -o -name '*.launch' -o -name '*.yaml' -o -name '*.yml' -o -name '*.xml' -o \
        -name '*.sh' -o -name '*.bash' -o -name '*.zsh' -o -name '*.rules' -o -name '*.service' -o \
        -name '*.txt' -o -name '*.md' -o -name '*.cfg' -o -name '*.ini' -o -name '*.json' -o \
        -name '*.urdf' -o -name '*.xacro' -o -name '*.cpp' -o -name '*.hpp' -o -name '*.h' -o \
        -name '*.c' -o -name '*.cmake' -o -name 'CMakeLists.txt' -o -name 'package.xml' \
      \) -print0 | sort -z | xargs -0 sha256sum 2>/dev/null
  ) > "$out" 2>&1 || true
}

hash_file_list() {
  local out="$PKG_DIR/hashes/system_config_files.sha256"
  : > "$out"
  for src in "$@"; do
    local real_src
    real_src="$(root_path "$src")"
    if [ -f "$real_src" ]; then
      sha256sum "$real_src" >> "$out" 2>/dev/null || true
    else
      printf 'MISSING  %s\n' "$src" >> "$out"
    fi
  done
}

ros_env_cmd() {
  local inner="$1"
  if [ -x /home/ubuntu/ros_ws/src/bringup/scripts/source_env.bash ]; then
    printf '/home/ubuntu/ros_ws/src/bringup/scripts/source_env.bash bash -lc %q' "$inner"
  else
    printf 'source /home/ubuntu/ros_ws/.typerc 2>/dev/null || true; source /opt/ros/melodic/setup.bash 2>/dev/null || true; source /home/ubuntu/ros_ws/devel/setup.bash 2>/dev/null || true; %s' "$inner"
  fi
}

collect_meta() {
  cat > "$PKG_DIR/diagnostics_meta.json" <<EOF
{
  "collector": "robot-support-roslander-collect",
  "collector_version": "2026-05-08",
  "model_id": "$MODEL_ID",
  "host_id": "$HOST_ID",
  "timestamp": "$TS",
  "rootfs_mode": "$(if [ -n "$ROOTFS" ]; then echo true; else echo false; fi)",
  "rootfs": "$ROOTFS",
  "expected_ros": "ROS1 melodic",
  "expected_workspace": "/home/ubuntu/ros_ws",
  "expected_autostart_service": "start_app_node.service"
}
EOF
}

collect_configs_and_hashes() {
  log "Collecting file structures and hashes"
  for d in \
    /home/ubuntu/ros_ws/src \
    /home/ubuntu/experiment_ws/src \
    /home/ubuntu/wifi_manager \
    /home/ubuntu/software \
    /etc/systemd/system \
    /etc/udev/rules.d \
    /etc/NetworkManager \
    /etc/docker \
    /etc/ros; do
    tree_dir "$d"
  done

  for d in \
    /home/ubuntu/ros_ws/src \
    /home/ubuntu/experiment_ws/src \
    /home/ubuntu/wifi_manager \
    /etc/systemd/system \
    /etc/udev/rules.d \
    /etc/NetworkManager \
    /etc/docker; do
    hash_selected_tree "$d"
  done

  local files=(
    /home/ubuntu/ros_ws/.typerc
    /home/ubuntu/ros_ws/.robotrc
    /home/ubuntu/ros_ws/.zshrc
    /home/ubuntu/.zshrc
    /home/ubuntu/.bashrc
    /home/ubuntu/ros_ws/src/bringup/scripts/source_env.bash
    /home/ubuntu/ros_ws/src/bringup/launch/bringup.launch
    /home/ubuntu/ros_ws/src/bringup/launch/rosbridge.launch
    /home/ubuntu/ros_ws/src/peripherals/launch/lidar.launch
    /home/ubuntu/ros_ws/src/peripherals/launch/depth_cam.launch
    /home/ubuntu/ros_ws/src/peripherals/launch/joystick_control.launch
    /home/ubuntu/ros_ws/src/driver/controller/launch/controller.launch
    /home/ubuntu/ros_ws/src/driver/controller/config/calibrate_params.yaml
    /home/ubuntu/ros_ws/src/slam/launch/slam.launch
    /home/ubuntu/ros_ws/src/slam/launch/include/robot.launch
    /home/ubuntu/ros_ws/src/slam/launch/include/slam_base.launch
    /home/ubuntu/wifi_manager/wifi_conf.py
    /etc/systemd/system/start_app_node.service
    /etc/systemd/system/wifi.service
    /etc/systemd/system/find_device.service
    /etc/systemd/system/remote.service
    /etc/systemd/system/button_scan.service
    /etc/udev/rules.d/lidar.rules
    /etc/udev/rules.d/99-ttyACM0.rules
    /etc/udev/rules.d/99-obsensor-libusb.rules
    /etc/udev/rules.d/xf_mic.rules
    /etc/NetworkManager/NetworkManager.conf
    /etc/docker/daemon.json
    /etc/fstab
    /etc/hostname
    /etc/hosts
  )
  for f in "${files[@]}"; do
    copy_file "$f"
  done
  hash_file_list "${files[@]}"
}

collect_runtime() {
  if [ -n "$ROOTFS" ]; then
    log "ROSLANDER_ROOTFS is set; runtime commands are skipped"
    printf 'Runtime commands skipped because ROSLANDER_ROOTFS=%s\n' "$ROOTFS" > "$PKG_DIR/runtime/runtime_skipped.txt"
    return
  fi

  log "Collecting host runtime information"
  run_cmd host/date.txt date
  run_cmd host/uname.txt uname -a
  run_cmd host/hostnamectl.txt hostnamectl
  run_cmd host/os_release.txt bash -lc 'cat /etc/os-release'
  run_cmd host/uptime.txt uptime
  run_cmd host/df.txt df -hT
  run_cmd host/free.txt free -h
  run_cmd host/ip_addr.txt ip addr
  run_cmd host/ip_route.txt ip route
  run_cmd host/groups.txt bash -lc 'id; groups; id ubuntu 2>/dev/null || true'
  run_cmd host/lsusb.txt lsusb
  run_cmd host/lsblk.txt lsblk -f
  run_cmd host/docker_ps.txt bash -lc 'docker ps -a 2>&1 || true'
  run_cmd host/docker_images.txt bash -lc 'docker images 2>&1 || true'

  log "Collecting service status"
  for svc in start_app_node wifi find_device remote button_scan docker NetworkManager; do
    run_shell "services/${svc}.status.txt" "systemctl status ${svc}.service --no-pager -l 2>&1 || systemctl status ${svc} --no-pager -l 2>&1 || true"
    run_shell "services/${svc}.is_enabled.txt" "systemctl is-enabled ${svc}.service 2>&1 || systemctl is-enabled ${svc} 2>&1 || true"
    run_shell "logs/journal_${svc}.txt" "journalctl -u ${svc}.service -n 220 --no-pager 2>&1 || true"
  done

  log "Collecting device status"
  run_shell devices/dev_listing.txt 'ls -l /dev/rrc /dev/lidar /dev/ydlidar /dev/rplidar /dev/input/js0 /dev/video* /dev/ttyACM* /dev/ttyUSB* 2>&1 || true'
  run_shell devices/input_devices.txt 'cat /proc/bus/input/devices 2>&1 || true'
  run_shell devices/asound_cards.txt 'cat /proc/asound/cards 2>&1 || true'
  run_shell devices/usb_tree.txt 'lsusb -t 2>&1 || true'
  for dev in /dev/rrc /dev/lidar /dev/ydlidar /dev/rplidar /dev/input/js0; do
    run_shell "devices/udevadm_$(safe_name "$dev").txt" "udevadm info -q all -n $dev 2>&1 || true"
  done

  log "Collecting ROS runtime information"
  run_shell ros/env.txt "$(ros_env_cmd 'env | sort | grep -E \"^(ROS|LIDAR|DEPTH|MACHINE|ROBOT|VERSION|ASR|BOARD|Astra|JETSON|HOST|MASTER)_?\" || true')"
  run_shell ros/rospack_profile.txt "$(ros_env_cmd 'rospack profile 2>&1 || true')"
  run_shell ros/rospack_list.txt "$(ros_env_cmd 'rospack list 2>&1 || true')"
  run_shell ros/rosnode_list.txt "$(ros_env_cmd 'rosnode list 2>&1 || true')"
  run_shell ros/rostopic_list.txt "$(ros_env_cmd 'rostopic list 2>&1 || true')"
  run_shell ros/rosservice_list.txt "$(ros_env_cmd 'rosservice list 2>&1 || true')"
  run_shell ros/rosparam_list.txt "$(ros_env_cmd 'rosparam list 2>&1 || true')"
  run_shell ros/rosparam_dump.yaml "$(ros_env_cmd 'rosparam dump /tmp/roslander_rosparam_dump.yaml 2>&1 >/tmp/roslander_rosparam_dump.log || true; cat /tmp/roslander_rosparam_dump.log 2>/dev/null; cat /tmp/roslander_rosparam_dump.yaml 2>/dev/null')"
  run_shell ros/roswtf.txt "$(ros_env_cmd 'roswtf 2>&1 || true')"

  local topics=(
    /scan /scan_raw /odom /odom_raw /imu /joint_states /rosout
    /robot_1/scan /robot_1/scan_raw /robot_1/odom /robot_1/odom_raw /robot_1/imu
    /robot_1/astra_camera/rgb/image_raw /robot_1/astra_camera/depth/image_raw
    /robot_1/gemini_camera/rgb/image_raw /robot_1/gemini_camera/depth/image_raw
    /compressed_image
  )
  for topic in "${topics[@]}"; do
    run_shell "ros/topic_info_$(safe_name "$topic").txt" "$(ros_env_cmd "rostopic info $topic 2>&1 || true")"
    run_shell "ros/topic_hz_$(safe_name "$topic").txt" "$(ros_env_cmd "timeout 7 rostopic hz $topic 2>&1 || true")"
  done

  if [ -d /home/ubuntu/.ros/log ]; then
    run_shell logs/ros_log_files.txt 'find /home/ubuntu/.ros/log -maxdepth 3 -type f -printf "%TY-%Tm-%Td %TH:%TM %s %p\n" 2>/dev/null | sort | tail -260'
    run_shell logs/ros_recent_errors.txt 'grep -R "ERROR\\|WARN\\|Exception\\|Traceback\\|No such file\\|failed\\|cannot\\|denied" -n /home/ubuntu/.ros/log/latest /home/ubuntu/.ros/log 2>/dev/null | tail -400 || true'
  fi
}

write_summary() {
  cat > "$PKG_DIR/README.txt" <<'EOF'
RosLander diagnostic package

This package is read-only evidence for technical support.
Primary expected runtime:
- ROS1 melodic
- workspace: /home/ubuntu/ros_ws
- autostart: start_app_node.service
- startup command: roslaunch bringup bringup.launch
- key devices: /dev/rrc, /dev/lidar or /dev/ydlidar, /dev/input/js0, Orbbec USB camera

Important files:
- diagnostics_meta.json
- host/
- services/
- devices/
- ros/
- logs/
- configs/
- structures/
- hashes/
EOF
}

main() {
  log "Starting RosLander diagnostic collection"
  if [ -n "$ROOTFS" ] && [ ! -d "$ROOTFS" ]; then
    echo "ROSLANDER_ROOTFS does not exist: $ROOTFS" >&2
    exit 2
  fi
  collect_meta
  collect_configs_and_hashes
  collect_runtime
  write_summary

  log "Creating tar.gz package"
  (cd "$WORK_DIR" && tar -czf "$OUT_DIR/${PKG_NAME}.tar.gz" "$PKG_NAME") || exit 1
  rm -rf "$WORK_DIR"
  log "Done: $OUT_DIR/${PKG_NAME}.tar.gz"
}

main "$@"
