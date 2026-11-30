# moAI-Anna model server

This folder contains the first reproducible self-hosted inference launcher for Anna. It runs model weights on a GPU server controlled by the moAI project and exposes the OpenAI-compatible API expected by the existing backend.

## What this does — and does not do

- Runs the open-weight Qwen3.5-9B checkpoint on our own GPU host.
- Names the served model `moai-anna`, matching the default `MOAI_MODEL_NAME` in the app.
- Requires an API key and binds vLLM to localhost by default.
- Does **not** make the base Qwen checkpoint an original moAI foundation model. This is the first privately hosted base model. The moAI-Anna fine-tuned checkpoint/adapters and evaluation set are later work.

The official Qwen instructions currently require the vLLM main/nightly build for Qwen3.5. The 9B model card gives a tensor-parallel-size 1 example, making it a more realistic first deployment. Check the model card again before provisioning hardware because inference support and requirements can change.

## Hardware and hosting

The first deployment target is Qwen3.5-9B on one compatible NVIDIA GPU. At bfloat16, 9B parameters alone represent roughly 18 GB of weights before runtime, vision and KV-cache overhead, so a GPU with more memory is preferable; the exact requirement must be benchmarked with the selected context length. The official 9B model card shows tensor parallel size 1.

Upgrade path: Qwen3.5-27B-GPTQ-Int4. Its official example uses tensor parallel size 4 and quantization `moe_wna16`. A full-precision 27B deployment has a much higher memory requirement. Treat these examples as planning references, not guarantees; verify VRAM, GPU interconnect, CUDA/driver compatibility, context length, image workload and concurrency before renting or buying hardware.

## Install on an Ubuntu GPU host

1. Install a supported NVIDIA driver and verify that `nvidia-smi` sees all intended GPUs.
2. Create an isolated Python environment with a Python version supported by the current vLLM nightly wheels.
3. Install the current Qwen3.5-compatible vLLM build:

```bash
python -m pip install -U uv
uv venv --python 3.12
source .venv/bin/activate
uv pip install vllm --torch-backend=auto --extra-index-url https://wheels.vllm.ai/nightly
```

4. Create a strong random API key on the server. Do not commit it to Git or send it in chat.
5. Start the server:

```bash
export MOAI_MODEL_API_KEY='set-a-long-random-secret-on-the-server'
export MOAI_MODEL_NAME='moai-anna'
export MOAI_TENSOR_PARALLEL_SIZE=1
export MOAI_MAX_MODEL_LEN=16384
bash model-server/start.sh
```

The first run downloads model weights and can take time. The default 16K context is deliberately conservative; increase it only after measuring memory headroom. The model's native context length is not a sensible initial GPU allocation target.

## Network security

The launcher binds to `127.0.0.1`, not the public network. Keep it that way unless there is a reviewed network design.

For the Render backend to reach the GPU host, expose the service through a private network or an HTTPS reverse proxy/tunnel with:
- TLS;
- API-key authentication (vLLM also checks `MOAI_MODEL_API_KEY`);
- inbound firewall restrictions where possible;
- rate limits and request-size limits;
- no public unauthenticated access to port 8000.

Do not put the model API key in frontend JavaScript, the PWA, GitHub, or a public issue. Store it only as a protected environment variable on the GPU host and in the Render backend service settings.

## Connect the Render backend

Set these protected environment variables on the existing `my-ai-cloud` web service:

- `MOAI_MODEL_BASE_URL=https://YOUR-PRIVATE-MODEL-HOST/v1`
- `MOAI_MODEL_NAME=moai-anna`
- `MOAI_MODEL_API_KEY=<same secret configured on the GPU host>`

The URL must point to the HTTPS reverse proxy/tunnel and end in `/v1`. Never use the localhost URL from Render: localhost would refer to the Render container, not the GPU host.

After the model host is healthy and reachable, test:
- `GET /v1/models` with the API key;
- text-only chat through Anna;
- one JPEG/PNG/WebP image;
- a short video upload (the web app extracts up to three frames; it does not send audio);
- timeout, invalid-key and unavailable-server behavior.

Anna is intentionally fail-closed: if the private model endpoint is missing or unavailable, she must report an error and must not silently use Groq, DeepSeek, OpenAI, Anthropic, Alice or another hosted AI model.

## References

- [Qwen3.5-27B-GPTQ-Int4 model card](https://huggingface.co/Qwen/Qwen3.5-9B)
- [vLLM Qwen3.5 recipe](https://docs.vllm.ai/projects/recipes/en/latest/Qwen/Qwen3.5.html)
- [vLLM supported models](https://docs.vllm.ai/en/stable/models/supported_models/)

## Current status

The launcher and instructions are in the repository. No GPU instance has been provisioned, no model weights have been downloaded to a production host, and no Render environment variables have been changed. The actual live model becomes available only after the owner chooses and provisions a suitable GPU host and configures the protected endpoint.
