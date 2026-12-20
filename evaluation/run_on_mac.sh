#!/usr/bin/env bash
# Runs the AI evaluation on your Mac with a free open-source model (Ollama) and the real embedding model.
#   1. install Ollama from https://ollama.com and open the Ollama app
#   2. start Docker Desktop
#   3. bash evaluation/run_on_mac.sh
# Takes about 30-60 minutes. The results are written to evaluation/results/.
set -euo pipefail
cd "$(dirname "$0")/.."
MODEL="${MODEL:-qwen2.5:3b}"

if ! curl -s http://localhost:11434/api/tags >/dev/null; then
  echo "Ollama is not running. Install it from https://ollama.com, open the Ollama app and run this script again."
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Start Docker Desktop and run this script again."
  exit 1
fi

echo "==> Downloading the model $MODEL (about 2 GB, only the first time)"
ollama pull "$MODEL"

echo "==> Building the AI service image"
docker compose build ai-service

# runs a Python script inside the AI service container (same code and libraries as the real system)
in_container() {
  docker compose run --rm --no-deps --user root \
    -v "$PWD/evaluation:/app/evaluation" \
    -e OLLAMA_URL=http://host.docker.internal:11434 \
    ai-service python "$@"
}

echo "==> 1/3 Retrieval with the real embedding model (a few minutes)"
for cfg in "heading 700" "fixed 200" "fixed 400" "fixed 800"; do
  set -- $cfg
  for k in 2 4; do
    in_container evaluation/run_eval.py --name "rag_fastembed_${1}${2}_k${k}" --retrieval-only \
      --embedding fastembed --chunking "$1" --chunk-size "$2" --top-k "$k" | tail -1
  done
done

echo "==> 2/3 Prompt verify v1 (zero-shot) with $MODEL (about 15-30 minutes)"
in_container evaluation/run_eval.py --name ollama_verify_v1 --llm ollama --model "$MODEL" \
  --prompts verify=v1 --embedding fastembed

echo "==> 3/3 Prompt verify v2 (few-shot + guardrails) with $MODEL (about 15-30 minutes)"
in_container evaluation/run_eval.py --name ollama_verify_v2 --llm ollama --model "$MODEL" \
  --prompts verify=v2 --embedding fastembed

in_container evaluation/compare.py > /dev/null
echo ""
echo "==> Done. Results: evaluation/results/summary.md"
echo "Now create the zip for Claude:"
echo "  cd ~/Downloads/DocVerify-AI && zip -r evaluation-results.zip evaluation/results"
