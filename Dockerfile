FROM python:3.12-slim
WORKDIR /app
COPY frontend /app/frontend
COPY scripts/serve_demo.py /app/scripts/serve_demo.py
EXPOSE 4173
CMD ["python", "/app/scripts/serve_demo.py", "--port", "4173"]
