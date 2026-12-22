FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY data data
COPY static static
RUN mkdir /data && useradd -m genie && chown -R genie:genie /data /app
USER genie
ENV TWIGGY_DB=/data/twiggy.db
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
