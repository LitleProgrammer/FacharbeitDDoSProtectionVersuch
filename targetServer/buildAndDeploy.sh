docker build -t ddos-experiment:latest . && \
docker run -d --restart=always \
  --name ddos-server \
  --cpus="0.2" \
  --memory="100m" \
  -p 3000:3000 \
  -v "$(pwd)":/app \
  ddos-experiment:latest
