# Dockerfile - builds a small Node container for your experiment
FROM node:18-slim

# Create app dir
WORKDIR /app

# Copy package.json if present (speeds rebuilds) and install
COPY package*.json ./
RUN npm ci --silent || npm install --silent

# Copy source
COPY . .

# Expose port
EXPOSE 3000

# Use a non-root user for safety (optional)
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# Start server
CMD ["node", "server.js"]