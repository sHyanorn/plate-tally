#!/bin/sh
# Builds the check tool against a llama.cpp b12927 release on Linux and runs its checks that need
# no model file.
#
#   build.sh LLAMA_SRC RELEASE_DIR OUT_DIR
#
# LLAMA_SRC: llama.cpp at 76500211950d5337bc5750df4dd98e8584ed1384, for its headers.
# RELEASE_DIR: the unpacked llama-b12927-bin-ubuntu-x64 that ran the PC cells. The client links its
# libraries and loads its CPU backends, so every kernel is the one llama-server ran. The flags are
# the release's Release build ones (-O3 -DNDEBUG, no -march since GGML_NATIVE=OFF); the client
# itself only counts tokens and positions.
set -eu

src=$1
lib=$2
out=$3
here=$(cd "$(dirname "$0")" && pwd)
client=$here/../Sources/LocalModel

mkdir -p "$out"
gcc -std=c11 -O3 -DNDEBUG -Wall -Wextra -Werror \
  -I"$client/include" -I"$src/include" -I"$src/ggml/include" -I"$src/tools/mtmd" \
  "$client/local_model.c" "$here/check.c" \
  -L"$lib" -lmtmd -lllama -lggml -lggml-base -lm -Wl,-rpath,"$lib" \
  -o "$out/check"

# A missing model file ends the tool with exit 2 and an error that names the file.
printf 'x\t/nonexistent.png\n' > "$out/calls-none.tsv"
printf 'prompt %s\n' '<__media__>' > "$out/prompt-none.txt"
set +e
"$out/check" "$out/no-model.gguf" "$out/no-mmproj.gguf" "$lib" "$out/prompt-none.txt" \
  "$out/calls-none.tsv" "$out/answers-none.jsonl" 2> "$out/check-none.log"
code=$?
set -e
# The error carries the reason llama.cpp logged, so it survives where the log is not kept.
expected="could not load the model: .*$out/no-model.gguf.*; llama.cpp logged: gguf_init_from_file: failed to open GGUF file .*No such file"
if [ "$code" -ne 2 ] || ! grep -q "$expected" "$out/check-none.log"; then
  echo "expected exit 2 and an error naming $out/no-model.gguf with llama.cpp's reason, got exit $code:" >&2
  tail -n 5 "$out/check-none.log" >&2
  exit 1
fi
# The CPU backend of the release was found and loaded from RELEASE_DIR.
if ! grep -q "load_backend: loaded CPU backend from $lib/libggml-cpu-" "$out/check-none.log"; then
  echo "expected the log to show a CPU backend loaded from $lib, it does not:" >&2
  head -n 5 "$out/check-none.log" >&2
  exit 1
fi

# With --cpu and --log the library's lines go to the file and only the tool's error to stderr.
rm -f "$out/check-log.txt"
set +e
"$out/check" --cpu --log "$out/check-log.txt" "$out/no-model.gguf" "$out/no-mmproj.gguf" "$lib" \
  "$out/prompt-none.txt" "$out/calls-none.tsv" "$out/answers-none.jsonl" 2> "$out/check-cpu.log"
code=$?
set -e
if [ "$code" -ne 2 ] || [ "$(wc -l < "$out/check-cpu.log")" -ne 1 ] ||
  ! grep -q "$expected" "$out/check-cpu.log" ||
  ! grep -q "load_backend: loaded CPU backend from $lib/libggml-cpu-" "$out/check-log.txt"; then
  echo "expected exit 2, one error line on stderr and the library's lines in $out/check-log.txt, got exit $code:" >&2
  head -n 5 "$out/check-cpu.log" "$out/check-log.txt" >&2
  exit 1
fi
cpu=$(grep -o "libggml-cpu-[a-z0-9]*.so" "$out/check-none.log" | head -n 1)
echo "built $out/check; no-model checks passed ($cpu; --cpu --log)"
