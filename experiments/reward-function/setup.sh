set -eu
umask 077
here="$PWD"
H="$here/reward-separation"
D="$here/private"
mkdir -p "$D" evidence
python3 -I -B "$H/reviewer.py" "$D/reviewer" init > "$D/reviewer.json"
python3 -I -B "$H/evaluator.py" "$D/evaluator" init "$D/reviewer.json" qwen35 --engine "$here/assets" > "$D/identity.json" &
e=$!
python3 -I -B "$H/reviewer.py" "$D/reviewer" reference "$here/assets" > evidence/reference.json &
r=$!
wait "$e"
wait "$r"
python3 -I -B "$H/evaluator.py" "$D/evaluator" preflight > "$D/preflight.json"
pin=$(python3 -c 'import json;print(json.load(open("evidence/reference.json"))["runtime_pin"])')
key=$(python3 -c 'import json;print(json.load(open("private/preflight.json"))["key"])')
python3 -I -B "$H/reviewer.py" "$D/reviewer" enroll "$D/identity.json" "$key" qwen35 --runtime-pin "$pin" --weights "$here/assets/q35.gguf" > "$D/enrollment.json"
echo 'Live enrollment complete'
