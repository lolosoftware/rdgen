FROM python:3.15-alpine

RUN apk upgrade --no-cache && adduser -D user && mkdir -p /opt/rdgen && chown user:user /opt/rdgen
USER user
WORKDIR /opt/rdgen
ENV PYTHONUNBUFFERED=1

COPY requirements.txt ./
RUN pip install --user --only-binary=:all: --no-cache-dir -r requirements.txt \
 && pip check

COPY manage.py gunicorn.conf.py ./
COPY rdgen/ ./rdgen/
COPY rdgenerator/ ./rdgenerator/
RUN python manage.py migrate --noinput

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1:8000/

CMD ["/home/user/.local/bin/gunicorn", "-c", "gunicorn.conf.py", "rdgen.wsgi:application"]
