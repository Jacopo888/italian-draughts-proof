#!/bin/bash
# Six more 178 pairs, gate off against gate on, campaign-shaped attempts: 900 s search cap, 40 GiB archive
# (docs/worklog/TABLE_LOCK.md, "178 settled"). Pairs 4-9 after the three of job 37591; the gate-off run starts on
# socket 0 and alternates. Body for scripts/cluster/sol_lungo.sh (label bloccorev).
export REV_ONLY=h178 REV_PAIRS=6 REV_SECS=900 REV_ARCH=40960 REV_FIRST_PAIR=4 REV_FIRST_SIDE=0 REV_SKIP_STRESS=1
source "$SRC/tools/tt_lock/rev_job.sh"
