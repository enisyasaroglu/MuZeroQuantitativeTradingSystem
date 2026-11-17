# Reproducible environment for training, evaluation and paper trading.
#
#   docker build -t muzero-trading .
#   docker run --rm muzero-trading                       # run the test suite
#   docker run --rm -v "$PWD/data:/app/data" -v "$PWD/runs:/app/runs" \
#       -v "$PWD/logs:/app/logs" muzero-trading python3 evaluate.py --split val
#
# Data, runs and logs are mounted rather than baked in: they are large,
# change often and are not part of the code.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=1

WORKDIR /app

# Dependencies first, so code changes do not reinstall them. The CPU-only
# PyTorch wheel avoids several GB of unused CUDA libraries.
COPY pyproject.toml README.md ./
RUN mkdir -p src configs \
    && pip install --extra-index-url https://download.pytorch.org/whl/cpu ".[dev,service]" \
    && pip uninstall -y muzero-trading-research

COPY . .
RUN pip install --no-deps -e . \
    && useradd --create-home app && chown -R app /app
USER app

CMD ["pytest", "-q"]
