#!/usr/bin/env bash
# Run from a terminal in the Jetson desktop session.
set -euo pipefail
cd "$(dirname "$0")/.."

need_desktop() {
  if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
    echo '请在 Jetson 接显示器后的 Ubuntu 桌面终端运行此命令。' >&2
    exit 1
  fi
}

# name, Argus sensor mode, width, height, output FPS
csi_profiles=(
  '720p30 4 1280 720 30'
  '720p60 4 1280 720 60'
  '1080p30 2 1920 1080 30'
  '1640x1232p30 3 1640 1232 30'
  '3280x1848p28 1 3280 1848 28'
  '3280x2464p21 0 3280 2464 21'
)

list_csi_profiles() {
  local i name mode width height fps
  for i in "${!csi_profiles[@]}"; do
    read -r name mode width height fps <<< "${csi_profiles[i]}"
    printf '%d) %-16s %d × %d @ %d FPS (mode %d)\n' \
      "$((i + 1))" "$name" "$width" "$height" "$fps" "$mode"
  done
}

preview_csi() {
  local profile="${1:-720p30}" choice row name mode width height fps
  case "$profile" in
    list) list_csi_profiles; return ;;
    menu)
      list_csi_profiles
      if ! read -r -p '选择编号（回车选 720p30）：' choice; then
        return 1
      fi
      choice=${choice:-1}
      if [[ ! "$choice" =~ ^[1-6]$ ]]; then
        echo '请选择 1 到 6。' >&2
        return 2
      fi
      profile=${csi_profiles[choice-1]%% *}
      ;;
  esac
  for row in "${csi_profiles[@]}"; do
    read -r name mode width height fps <<< "$row"
    if [[ "$profile" == "$name" ]]; then
      need_desktop
      printf 'IMX219：%s × %s @ %s FPS（mode %s）。按 Ctrl+C 停止后可切换规格。\n' \
        "$width" "$height" "$fps" "$mode"
      echo '若摄像头已被实时观察占用，请先在控制台停止观察。'
      exec gst-launch-1.0 -e nvarguscamerasrc sensor-id=0 sensor-mode="$mode" \
        ! "video/x-raw(memory:NVMM),width=$width,height=$height,format=NV12,framerate=$fps/1" \
        ! nvvidconv ! 'video/x-raw,format=BGRx' ! videoconvert ! autovideosink sync=false
    fi
  done
  printf '未知规格：%s。请用 csi list 查看可选规格。\n' "$profile" >&2
  return 2
}

detect() {
  local binary=./build/jetson/coco-context
  local defaults=() option value argument
  if [[ ! -x "$binary" ]]; then binary=./build/coco-context; fi
  if [[ ! -x "$binary" ]]; then
    echo '找不到 coco-context，请先构建 C++ 实时识别程序。' >&2
    return 1
  fi
  if [[ "${1:-}" == --help ]]; then exec "$binary" "$@"; fi
  for option in --source --model --pet-gallery; do
    for argument in "$@"; do
      if [[ "$argument" == "$option" ]]; then continue 2; fi
    done
    case "$option" in
      --source) value=csi ;;
      --model) value=yolov8n_raw.engine ;;
      --pet-gallery)
        value=data/gallery.json
        if [[ ! -f "$value" ]]; then continue; fi
        ;;
    esac
    defaults+=("$option" "$value")
  done
  echo '实时识别：若网页正在观察同一摄像头，请先停止。按 Ctrl+C 退出。' >&2
  exec "$binary" "${defaults[@]}" "$@"
}

python_tool() {
  local script=$1 python
  shift
  python="${COCO_PYTHON:-}"
  if [[ -z "$python" ]]; then
    python=python3
    if [[ -x "$HOME/venvs/pet-edge/bin/python" ]]; then
      python="$HOME/venvs/pet-edge/bin/python"
    fi
  fi
  exec "$python" "prototypes/python/$script.py" "$@"
}

case "${1:-help}" in
  panel)
    need_desktop
    # The control panel may listen on one specific LAN address.
    host=$(ss -H -4ltn 'sport = :8092' | awk 'NR == 1 {sub(/:8092$/, "", $4); print $4}')
    if [[ -z "$host" || "$host" == "0.0.0.0" || "$host" == "*" ]]; then
      host=127.0.0.1
    fi
    exec xdg-open "${COCO_PANEL_URL:-http://$host:8092/}"
    ;;
  key)
    exec cat "$HOME/.config/coco-control/key"
    ;;
  csi)
    if (( $# > 2 )); then
      echo '用法：jetson-desktop.sh csi [规格|list|menu]' >&2
      exit 2
    fi
    preview_csi "${2:-720p30}"
    ;;
  detect)
    shift
    detect "$@"
    ;;
  status|events)
    route=v1/context/current
    if [[ "$1" == events ]]; then route=v1/events; fi
    exec curl --fail --silent --show-error --max-time 5 "${COCO_API_URL:-http://127.0.0.1:8090}/$route"
    ;;
  infer)
    shift
    if [[ "${1:-}" != --help ]]; then need_desktop; fi
    python_tool infer --source csi "$@"
    ;;
  enroll)
    shift
    python_tool enroll_pet "$@"
    ;;
  gallery)
    shift
    python_tool build_gallery "$@"
    ;;
  replay)
    replay=./build/jetson/coco-poc
    if [[ ! -x "$replay" ]]; then replay=./build/coco-poc; fi
    if [[ ! -x "$replay" ]]; then
      echo '找不到 coco-poc，请先构建项目。' >&2
      exit 1
    fi
    if [[ -n "$(ss -H -4ltn 'sport = :8091')" ]]; then
      echo '回放端口 8091 已占用。可直接打开 http://127.0.0.1:8091/，或先停止已有的回放。'
      exit 1
    fi
    echo '在 Jetson 浏览器打开 http://127.0.0.1:8091/ 。按 Ctrl+C 退出。'
    exec "$replay" --db data/poc_replay_desktop.db --port 8091
    ;;
  help|-h|--help)
    cat <<'HELP'
用法：./scripts/jetson-desktop.sh <命令>
  panel   在 Jetson 桌面浏览器打开控制台
  key     在当前终端查看控制口令
  csi [规格|list|menu]  预览 IMX219（默认 720p30）、列出规格或打开菜单
  detect [参数]         启动 C++ 人/猫实时识别，默认 CSI + TensorRT
  status | events       查询识别状态或最近事件（JSON）
  infer [参数]          用 Python 运行带检测框的桌面预览
  enroll --name 名字    采集宠物身份样本
  gallery [参数]        从采集样本生成身份库
  replay                启动桌宠模拟回放
HELP
    ;;
  *)
    echo '未知命令。请运行 ./scripts/jetson-desktop.sh help。' >&2
    exit 2
    ;;
esac
