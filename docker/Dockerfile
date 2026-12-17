# One image, two variants:
#   docker build -f docker/Dockerfile --build-arg VARIANT=gpu -t kanglish-stt:gpu .
#   docker build -f docker/Dockerfile --build-arg VARIANT=cpu -t kanglish-stt:cpu .
# The GPU variant gets CUDA from the torch cu128 wheels; only the host NVIDIA driver
# is needed (passed through by Docker Desktop / WSL2). The same image runs on a rented GPU.
ARG PYTHON_IMAGE=python:3.11.13-slim-bookworm
FROM ${PYTHON_IMAGE}

ARG VARIANT=gpu
ARG TORCH_VERSION=2.9.1

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    WANDB_MODE=disabled \
    WANDB_DISABLED=true

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential git ffmpeg sox libsndfile1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements/ requirements/

RUN set -eux; \
    case "$VARIANT" in \
      gpu) TORCH_INDEX=https://download.pytorch.org/whl/cu128 ;; \
      cpu) TORCH_INDEX=https://download.pytorch.org/whl/cpu ;; \
      *) echo "VARIANT must be gpu or cpu" >&2; exit 1 ;; \
    esac; \
    pip install --index-url "$TORCH_INDEX" "torch==${TORCH_VERSION}"; \
    pip install -c requirements/constraints.txt -r requirements/base.txt; \
    pip freeze > /app/requirements.lock; \
    echo "$VARIANT" > /app/VARIANT

COPY . .

CMD ["python", "scripts/gpu_smoke_test.py"]
