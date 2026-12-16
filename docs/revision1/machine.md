# Machine facts (revision 1)

Recorded 2026-12-16T21:24:59+04:00 on branch revision-1.

## uname -a
```
Linux Zeus 7.2.8-9-omarchy #1 SMP PREEMPT_DYNAMIC Sat, 17 Oct 2026 22:09:33 +0000 x86_64 GNU/Linux
```

## Kernel config
```
source: /proc/config.gz
CONFIG_PREEMPT_BUILD=y
CONFIG_PREEMPT=y
# CONFIG_PREEMPT_LAZY is not set
# CONFIG_PREEMPT_RT is not set
CONFIG_PREEMPT_COUNT=y
CONFIG_PREEMPTION=y
CONFIG_PREEMPT_DYNAMIC=y
CONFIG_PREEMPT_RCU=y
# CONFIG_HZ_100 is not set
# CONFIG_HZ_250 is not set
# CONFIG_HZ_300 is not set
CONFIG_HZ_1000=y
CONFIG_HZ=1000
CONFIG_PREEMPT_NOTIFIERS=y
# CONFIG_PREEMPT_TRACER is not set
# CONFIG_PREEMPTIRQ_DELAY_TEST is not set
```

## cpuidle
```
current_driver: acpi_idle
current_governor_ro: menu
current_governor: menu

cpu0 idle states (name, latency us, disable):
state0 name=POLL latency=0 disable=0
state1 name=C1 latency=1 disable=0
state2 name=C2 latency=18 disable=0
state3 name=C3 latency=350 disable=0
```

## cpufreq / SMT / cmdline
```
scaling_driver: amd-pstate-epp
scaling_governor: powersave
energy_performance_preference: power
boost (cpufreq/boost): 1
no_turbo (intel_pstate): not available
amd_pstate status: active
SMT control: on
SMT active: 1
cmdline: cryptdevice=UUID=<redacted>:omarchy_root root=/dev/mapper/omarchy_root zswap.enabled=0 rootflags=subvol=@ rw rootfstype=btrfs rtc_cmos.use_acpi_alarm=1 resume=/dev/mapper/omarchy_root resume_offset=1930121 systemd.tty.term.console=dumb initramfs_async=0 quiet splash loglevel=0 systemd.show_status=false rd.udev.log_level=0 vt.global_cursor_default=0
```

## Toolchain
```
glibc: ldd (GNU libc) 2.44
gcc: gcc (GCC) 16.2.1 20260810
sqlite3 library: 3.54.0
```

## Comparison with first study

First-study values are read from the environment snapshot that every first-study
session JSON records at its start and end (`manifest_start` / `manifest_end`,
written by `scripts/manifest.py`), plus the standalone manifest. That is 16
snapshots, from harness validation (2026-10-14 22:09 +0530) to E10
(2026-10-16 23:30 +0530):

- `results/manifests/manifest-45dc2ca9a840-20261014T221442.json`
- `results/validation/validation-20261014T221052.json`, `validation-20261014T221255.json`
- `results/{e1,e2,e3,e4,e5,e6,e7,e8,e10,t3}/session-*.json` (start and end)
- `results/e9/session-20261016T225741.json` (start only; the session stopped at its second run) and `session-20261016T225843.json`

All 16 snapshots agree on every field below. cpufreq fields are recorded as the
set of values over all CPUs, and each set had one member.

| Setting | First study (all snapshots) | Now (2026-12-16) | Same? |
|---|---|---|---|
| Kernel | 7.2.5-3-omarchy | 7.2.8-9-omarchy | **no** |
| cpufreq driver | amd-pstate-epp | amd-pstate-epp | yes |
| cpufreq governor | performance | powersave | **no** |
| EPP | performance | power | **no** |
| Boost (`cpufreq/boost`) | 1 | 1 | yes |
| SMT control | on | on | yes |
| cpuidle states (cpu0) | POLL 0, C1 1, C2 18, C3 350 µs; none disabled | same | yes |
| Clocksource | tsc | tsc | yes |
| glibc | 2.44 | 2.44 | yes |
| gcc | 16.2.1 20260810 | 16.2.1 20260810 | yes |
| Power | AC online (battery charging 99%, later full 100%) | **AC offline, on battery, 12%, discharging** | **no** |

Not recorded in the first study: kernel `CONFIG_HZ` / `CONFIG_PREEMPT*`, the
cpuidle driver and governor, and the full kernel cmdline. The recorded
`kernel_cmdline_relevant` field was an empty list.

No system setting was changed while recording this section.
