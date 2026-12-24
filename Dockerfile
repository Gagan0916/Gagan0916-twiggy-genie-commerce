FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=build_ca if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi && pip install --no-cache-dir -r requirements.txt && useradd -m twiggy && mkdir /data && chown twiggy /data
COPY --chown=twiggy:twiggy *.py index.html ./
COPY --chown=twiggy:twiggy twiggy_genie_v1 ./twiggy_genie_v1
COPY --chown=twiggy:twiggy static ./static
COPY --chown=twiggy:twiggy migrations ./migrations
COPY --chown=twiggy:twiggy docs/official.sha256 ./docs/
ENV DATABASE=/data/twiggy.db
USER twiggy
CMD ["sh","-c","exec python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8081}"]
