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
    need_desktop
    echo '按 Ctrl+C 退出。若摄像头已被实时观察占用，请先在控制台停止观察。'
    exec gst-launch-1.0 -e nvarguscamerasrc sensor-id=0 \
      ! 'video/x-raw(memory:NVMM),width=1280,height=720,format=NV12,framerate=30/1' \
      ! nvvidconv ! 'video/x-raw,format=BGRx' ! videoconvert ! autovideosink sync=false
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
  csi     在显示器上直接预览 CSI 画面
  replay  启动桌宠模拟回放
HELP
    ;;
  *)
    echo '未知命令。请运行 ./scripts/jetson-desktop.sh help。' >&2
    exit 2
    ;;
esac
