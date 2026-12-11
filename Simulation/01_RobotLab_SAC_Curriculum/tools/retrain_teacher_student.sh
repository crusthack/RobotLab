#!/bin/bash
# 선생 → 선생 확인 → 증류 → 비대칭 SAC → 학생 평가를 한 번에 돌린다 (선생_재학습.md).
# 터미널을 닫아도 계속 돌도록 setsid nohup으로 띄운다:
#
#   cd Simulation/01_RobotLab_SAC_Curriculum
#   setsid nohup tools/retrain_teacher_student.sh > outputs/retrain_v5.out 2>&1 < /dev/null &
#   tail -f outputs/retrain_v5/status.log
#
# 환경변수로 바꿀 수 있다 (기본값은 2026-12-11 teacher_s13_v4_long → asym_s13_v4l과 같은 설정):
#   NAME=v5  STEPS=3500000  DEVICE=cuda  DISTILL_ROUNDS=16  DISTILL_EPISODES=96  ASYM_STEPS=1000000
#   SEEDS_A=0-99  SEEDS_B=100-299  DRAG_N=100  SKIP_TEACHER=1 (선생이 이미 있으면 그 뒤부터)
# 진행 기록은 outputs/retrain_$NAME/status.log, 끝나면 outputs/retrain_$NAME/DONE (ok 또는 failed).
set -u
cd "$(dirname "$0")/.."
NAME=${NAME:-v5}; STEPS=${STEPS:-3500000}; DEVICE=${DEVICE:-cuda}
DISTILL_ROUNDS=${DISTILL_ROUNDS:-16}; DISTILL_EPISODES=${DISTILL_EPISODES:-96}; ASYM_STEPS=${ASYM_STEPS:-1000000}
SEEDS_A=${SEEDS_A:-0-99}; SEEDS_B=${SEEDS_B:-100-299}; DRAG_N=${DRAG_N:-100}
T=teacher_s13_$NAME; D=distill_s13_$NAME; A=asym_s13_$NAME
P=outputs/retrain_$NAME; mkdir -p "$P"
PY="env -u PYTHONPATH .venv/bin/python"
log() { echo "[$(date '+%F %T')] $*" | tee -a "$P/status.log"; }
fail() { log "FAILED: $*"; echo failed > "$P/DONE"; exit 1; }
summary() { tr -d '\n ' < "$1" | grep -o '"successes":[0-9]*' | head -1; }
evaluate() {  # evaluate <policy> <out dir> <seeds> <log>
  $PY -m pick_place.evaluate --policy "$1" --seeds "$3" --output-dir "$2" > "$4" 2>&1
}
reasons() { cat "$@" | grep '^trial' | awk '$8=="fail"{print $9}' | sort | uniq -c | tr -s ' ' | tr '\n' ' '; }

log "start NAME=$NAME STEPS=$STEPS DEVICE=$DEVICE commit=$(git rev-parse --short HEAD)"
grep -q '"low_move"' pick_place/reward.py || fail "reward.py에 low_move가 없다 (git pull 필요)"

if [[ "${SKIP_TEACHER:-0}" != 1 ]]; then
  log "teacher start ($T, $STEPS steps)"
  $PY -m pick_place.train --role teacher --run-name $T --steps $STEPS --device $DEVICE --save-replay-buffer \
      > outputs/$T.log 2>&1 || fail "teacher (outputs/$T.log)"
  log "teacher done: $(tail -1 outputs/$T.log)"
fi
[[ -f outputs/$T/policy_final.zip ]] || fail "outputs/$T/policy_final.zip 없음"
for m in best final; do
  evaluate outputs/$T/policy_$m.zip outputs/$T/eval100_$m $SEEDS_A $P/teacher_eval_$m.log &
done
wait
for m in best final; do log "teacher $m $SEEDS_A: $(summary outputs/$T/eval100_$m/evaluation_summary.json) | fail $(reasons $P/teacher_eval_$m.log)"; done
PYTHONPATH=$PWD .venv/bin/python tools/drag_check.py outputs/$T/policy_final.zip 0 $DRAG_N config \
    > $P/drag_teacher.json 2> $P/drag_teacher.err && python3 tools/summ.py $P/drag_teacher.json > $P/drag_teacher.txt 2>&1
log "teacher drag check done ($P/drag_teacher.txt)"

log "distill start ($D, ${DISTILL_ROUNDS}x${DISTILL_EPISODES})"
$PY -m pick_place.distill --teacher outputs/$T/policy_final.zip --run-name $D \
    --rounds $DISTILL_ROUNDS --episodes $DISTILL_EPISODES > outputs/$D.log 2>&1 || fail "distill (outputs/$D.log)"
log "distill done: $(tr -d '\n ' < outputs/$D/metrics.json | grep -o '"best_validation":{[^}]*}')"

log "asymmetric start ($A, $ASYM_STEPS steps)"
$PY -m pick_place.train --role asymmetric --init-policy outputs/$D/policy_best.zip --teacher outputs/$T/policy_final.zip \
    --run-name $A --steps $ASYM_STEPS --device $DEVICE > outputs/$A.log 2>&1 || fail "asymmetric (outputs/$A.log)"
log "asymmetric done: $(tail -1 outputs/$A.log)"

R=outputs/$A
evaluate outputs/$D/policy_best.zip outputs/$D/eval100_best $SEEDS_A $P/distill_evalA.log &
evaluate outputs/$D/policy_best.zip outputs/$D/eval200_seeds${SEEDS_B}_best $SEEDS_B $P/distill_evalB.log &
for m in best final; do
  evaluate $R/policy_$m.zip $R/eval100_$m $SEEDS_A $P/asym_evalA_$m.log &
  evaluate $R/policy_$m.zip $R/eval200_seeds${SEEDS_B}_$m $SEEDS_B $P/asym_evalB_$m.log &
done
wait
log "distill best: $SEEDS_A $(summary outputs/$D/eval100_best/evaluation_summary.json) | $SEEDS_B $(summary outputs/$D/eval200_seeds${SEEDS_B}_best/evaluation_summary.json) | fail $(reasons $P/distill_evalA.log $P/distill_evalB.log)"
for m in best final; do
  log "asym $m: $SEEDS_A $(summary $R/eval100_$m/evaluation_summary.json) | $SEEDS_B $(summary $R/eval200_seeds${SEEDS_B}_$m/evaluation_summary.json) | fail $(reasons $P/asym_evalA_$m.log $P/asym_evalB_$m.log)"
  PYTHONPATH=$PWD .venv/bin/python tools/drag_check.py $R/policy_$m.zip 0 $DRAG_N config > $P/drag_asym_$m.json 2> $P/drag_asym_$m.err
done
python3 tools/summ.py $P/drag_asym_best.json $P/drag_asym_final.json > $P/drag_asym.txt 2>&1
log "all done. 비교 기준: asym_s13_v4l best = 0-99 81, 100-299 155 (236/300)"
echo ok > "$P/DONE"
