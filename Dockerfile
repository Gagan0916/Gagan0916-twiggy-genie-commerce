FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m twiggy && mkdir /data && chown twiggy /data
COPY --chown=twiggy:twiggy *.py index.html ./
COPY --chown=twiggy:twiggy twiggy_genie_v1 ./twiggy_genie_v1
COPY --chown=twiggy:twiggy static ./static
ENV DATABASE=/data/twiggy.db
USER twiggy
CMD ["sh","-c","exec python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8081}"]
