# API container (ex 1)
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y python3 python3-pip python3-venv
WORKDIR /code
COPY . .
RUN python3 -m venv /venv && /venv/bin/pip install -r requirements-dev.txt
ENV PATH=/venv/bin:$PATH
EXPOSE 8000
CMD ["/venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
