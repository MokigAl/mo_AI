#!/usr/bin/env bash
set -euo pipefail

: "${MOAI_MODEL_API_KEY:?Set MOAI_MODEL_API_KEY before starting the model server}"

MODEL_ID="${MOAI_BASE_MODEL_ID:-Qwen/Qwen3.5-27B-GPTQ-Int4}"
MODEL_NAME="${MOAI_MODEL_NAME:-moai-anna}"
TENSOR_PARALLEL_SIZE="${MOAI_TENSOR_PARALLEL_SIZE:-4}"
MAX_MODEL_LEN="${MOAI_MAX_MODEL_LEN:-32768}"
PORT="${MOAI_MODEL_PORT:-8000}"

exec vllm serve "$MODEL_ID" \
  --served-model-name "$MODEL_NAME" \
  --host 127.0.0.1 \
  --port "$PORT" \
  --tensor-parallel-size "$TENSOR_PARALLEL_SIZE" \
  --max-model-len "$MAX_MODEL_LEN" \
  --reasoning-parser qwen3 \
  --quantization moe_wna16 \
  --api-key "$MOAI_MODEL_API_KEY"
