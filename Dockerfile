FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN python3 -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
RUN mkdir /data && chown 10001:10001 /data && chmod 700 /data
COPY --chmod=755 viewer ./viewer
USER 10001:10001
EXPOSE 8080
CMD ["python3","-m","uvicorn","viewer.main:app","--host","0.0.0.0","--port","8080","--no-proxy-headers","--no-access-log"]
