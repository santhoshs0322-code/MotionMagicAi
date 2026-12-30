FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core fonts-noto-core fonts-noto-cjk libfribidi0 pango1.0-tools && rm -rf /var/lib/apt/lists/*
RUN addgroup --system motion && adduser --system --ingroup motion motion
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
RUN python -c "from PIL import features, ImageFont; assert features.check('raqm'); [ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoSans'+s+'-Regular.ttf', 24) for s in ('Tamil', 'Telugu', 'Devanagari')]"
RUN pango-view --no-display --pixels --background=transparent --foreground="#ffffff" --font="Noto Sans 32" --width=360 --wrap=word-char --text="Hello العربية 中文 தமிழ்" --output=/tmp/script-check.png && test -s /tmp/script-check.png && rm /tmp/script-check.png
COPY --chown=motion:motion . .
USER motion
EXPOSE 8000
# Render's pre-deploy command is not available on every plan. Apply the idempotent
# database setup here as a no-Shell fallback before accepting any login requests.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py sync_provider_rates && python manage.py sync_web_packs && python manage.py bootstrap_owner && exec gunicorn --config config/gunicorn.conf.py config.wsgi:application"]
