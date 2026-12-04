FROM python:3.12-slim
ARG HUB_BUILD_SHA=unknown
LABEL org.opencontainers.image.revision=$HUB_BUILD_SHA
ENV HUB_BUILD_SHA=$HUB_BUILD_SHA
WORKDIR /service
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home hub
COPY hub ./hub
USER 10001:10001
EXPOSE 8090
CMD ["uvicorn","hub.api:create_app","--factory","--host","0.0.0.0","--port","8090","--no-access-log"]
