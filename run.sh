#!/usr/bin/env bash
# Starts the exercise.
#   ./run.sh         Task 1: the reference robot, no coordinator
#   ./run.sh mine    Tasks 2-4: your code in my_code/ (callbacks.py and coordinator.py)
# Ctrl+C stops it and draws the run into run.pdf. Everything is logged in run.log.
set -e
cd "$(dirname "$0")"

MODE=${1:-reference}
case "$MODE" in
  reference|mine) ;;
  *) echo "usage: ./run.sh [mine]"; exit 1 ;;
esac

if ! docker image inspect dineros-student-2 >/dev/null 2>&1; then
  if [ ! -f dineros-student-2.tar.gz ]; then
    echo "dineros-student-2.tar.gz is missing: put it into this folder (next to run.sh)."; exit 1
  fi
  echo "Loading the image (once, takes a few minutes) ..."
  docker load -i dineros-student-2.tar.gz
fi

docker compose --progress quiet up -d

cat <<EOF

  Starting ($MODE). Open in your browser:
    RViz           http://localhost:${DINEROS_VNC_PORT:-6080}/vnc.html   (click Connect)
    control panel  http://localhost:${DINEROS_PANEL_PORT:-8080}
    live net       link "live net: Controller" in the control panel
  The robot is ready after about 20 s. Stop with Ctrl+C.

EOF

TTY=-T
if [ -t 0 ] && [ -t 1 ]; then TTY=; fi

docker compose exec $TTY dineros bash -c "
  source /etc/dineros.bashrc
  cd /work
  trap 'true' INT    # Ctrl+C stops the launch, then the trace is drawn
  ros2 launch dineros_control_panel exercise2.launch.py code:=$MODE 2>&1 | tee run.log \
    | grep --line-buffered -E 'control_panel\]: (#|battery_low|input signal)|sorting_coordinator\]: battery|Traceback|Error|my_code' \
    | sed -u -E 's/^\[[^]]*\] \[[A-Z]+\] \[[0-9.]+\] \[[a-z_]+\]: //'
  trace=\$(ls -t dineros_trace_*.csv 2>/dev/null | head -1)
  if [ -n \"\$trace\" ]; then
    python3 /opt/dineros/dineros-runviz.pyz \"\$trace\" -o run.pdf --title \"\$trace ($MODE)\" > /dev/null \
      && echo && echo \"  The run is drawn in run.pdf (\$trace)\"
  fi
"
