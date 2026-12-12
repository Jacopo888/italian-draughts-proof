# Laboratory 1, job 6 (label lab1): the lab1_* behavioural suite with the
# recommended evaluation WITHOUT epsilon (job 5 showed that epsilon alone ends
# the premise of grafi_obbligatori case C5).
export LAB1_OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4" LAB1_SEL="^lab1_"
. solver/cluster_jobs/lab1_04_suite.sh
