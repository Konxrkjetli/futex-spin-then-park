#!/usr/bin/env bash
# Revision 1, root-only experiments (RESEARCH_PHASE.md section 5.11 C):
#   e15  idle-state sensitivity: the 12 unloaded E1 conditions with every cpuidle state whose
#        exit latency is > 1 us disabled on all CPUs (3 runs each); flags are ALWAYS restored.
#   e16  barging trace: `perf sched record` of one S1 T=8 run each for park, stp:37850, ada,
#        ticket:4750; bench JSON saved next to each trace.
#   e17  turbo off (optional): cpufreq/boost = 0 for the E17 runs (40); the previous value is
#        ALWAYS restored.
# usage: sudo ./scripts/revision1_root.sh e15|e16|e17
# Every command is printed before it runs. Refuses to run without root. Never pushes anything.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "refusing to run: this script needs root (sudo ./scripts/revision1_root.sh e15|e16|e17)" >&2
  exit 1
fi
what="${1:-}"
if [[ "$what" != e15 && "$what" != e16 && "$what" != e17 ]]; then
  echo "usage: sudo ./scripts/revision1_root.sh e15|e16|e17" >&2
  exit 2
fi
user="${SUDO_USER:-}"
if [[ -z "$user" || "$user" == root ]]; then
  echo "refusing to run: start it with sudo from your own account (SUDO_USER is empty)" >&2
  exit 2
fi

cd "$(dirname "$0")/.."
run() { echo "+ $*"; "$@"; }
as_user() { run sudo -u "$user" "$@"; }

if [[ -n "$(git status --porcelain -- src tests scripts config Makefile)" ]]; then
  echo "refusing to run: uncommitted changes in code/config" >&2
  exit 1
fi
as_user make -s all

if [[ "$what" == e15 ]]; then
  out=results/e15
  as_user mkdir -p "$out"
  saved="$out/cpuidle-flags-saved.txt"
  : > "$saved"
  chown "$user" "$saved"
  restore() {
    echo "+ restoring cpuidle disable flags from $saved"
    while read -r path val; do
      [[ -n "$path" ]] && echo "$val" > "$path"
    done < "$saved"
    echo "restored; current flags:"
    grep -H . /sys/devices/system/cpu/cpu0/cpuidle/state*/disable || true
  }
  trap restore EXIT
  for d in /sys/devices/system/cpu/cpu[0-9]*/cpuidle/state[0-9]*; do
    lat=$(<"$d/latency")
    echo "$d/disable $(<"$d/disable")" >> "$saved"
    if (( lat > 1 )); then
      echo "+ echo 1 > $d/disable   # exit latency ${lat} us"
      echo 1 > "$d/disable"
    fi
  done
  cp "$saved" "$out/cpuidle-flags-before.txt"
  chown "$user" "$out/cpuidle-flags-before.txt"
  # Same runner, same wakebench path as E1; the runner runs as the invoking user so that
  # results/ is not root-owned. The runner is resumable.
  as_user env FL_E15_ROOT=1 python3 scripts/run_experiments.py e15
  exit 0
fi

if [[ "$what" == e17 ]]; then
  boost=/sys/devices/system/cpu/cpufreq/boost
  [[ -w "$boost" ]] || { echo "refusing to run: $boost is missing or not writable" >&2; exit 1; }
  out=results/e17
  as_user mkdir -p "$out"
  before=$(<"$boost")
  echo "$before" > "$out/boost-before.txt"
  chown "$user" "$out/boost-before.txt"
  restore_boost() {
    echo "+ echo $before > $boost   # restore"
    echo "$before" > "$boost"
    echo "restored; boost = $(<"$boost")"
  }
  trap restore_boost EXIT
  echo "+ echo 0 > $boost"
  echo 0 > "$boost"
  # The runner records cpufreq (incl. boost) in its session manifest at start and end.
  as_user env FL_E17=1 python3 scripts/run_experiments.py e17
  exit 0
fi

# e16
out=results/e16
as_user mkdir -p "$out"
command -v perf >/dev/null || { echo "perf not found" >&2; exit 1; }
calib=$(sudo -u "$user" ./build/calib tsc-hz)
tsc_hz=$(python3 -c 'import json,sys; print("%.0f" % json.loads(sys.argv[1])["tsc_hz"])' "$calib")
ipn=$(python3 -c 'import json,sys; print("%.5f" % json.loads(sys.argv[1])["iters_per_ns"])' "$calib")
while IFS=$'\t' read -r label args; do
  [[ -z "$label" ]] && continue
  echo "+ perf sched record -o $out/$label.data -- ./build/bench $args --iters-per-ns $ipn ..."
  eval "env FL_TSC_HZ=$tsc_hz perf sched record -o $out/$label.data -- ./build/bench $args \
        --iters-per-ns $ipn --hist-out $out/$label.hist.csv --windows-out $out/$label.win.csv \
        > $out/$label.json"
  chown "$user" "$out"/"$label".*
done < <(python3 scripts/experiments.py e16-args)
echo "e16 done: traces and JSON in $out"
