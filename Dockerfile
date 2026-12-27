ARG PYTHON_IMAGE=python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
FROM ${PYTHON_IMAGE} AS build
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN python -m pip install --no-cache-dir uv==0.14.0
COPY pyproject.toml uv.lock ./
ARG CATALOGLINK_DENSE=0
RUN if [ "$CATALOGLINK_DENSE" = "1" ]; then \
      uv sync --locked --no-dev --no-install-project --extra dense; \
    else \
      uv sync --locked --no-dev --no-install-project; \
    fi
COPY src ./src
RUN if [ "$CATALOGLINK_DENSE" = "1" ]; then \
      uv sync --locked --no-dev --no-editable --extra dense; \
    else \
      uv sync --locked --no-dev --no-editable; \
    fi

FROM ${PYTHON_IMAGE}
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
COPY --from=build /app/.venv /app/.venv
COPY scripts/demo.py ./scripts/demo.py
COPY tests/fixtures ./tests/fixtures
RUN mkdir /demo && chown 10001:10001 /demo
USER 10001:10001
ENTRYPOINT ["python", "-m", "cataloglink.cli"]
CMD ["--help"]
