# Docker Setup Guide for Legal RAG Chatbot

Use Docker Compose to run the API, Nginx, and MongoDB on your development machine.

## Configure environment variables

From the `docker` directory, copy `env/.env.example.app` to `env/.env.app` and `env/.env.example.mongodb` to `env/.env.mongodb`. Keep API keys in the local environment files.

- Set the generation and embedding providers, model IDs, and embedding dimension in `.env.app`.
- Set `OPENAI_API_URL` to the OpenAI-compatible base URL reachable from the API container. With Ollama on Docker Desktop, use `http://host.docker.internal:11434/v1` if Ollama is reachable on that interface. Limit access to the trusted local network. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/) and [Ollama local configuration](https://docs.ollama.com/faq).
- If you enable Grafana, copy `env/.env.example.grafana` to `env/.env.grafana` and set a unique administrator password before starting it.

## Start the Docker Containers

1. **Navigate to the docker directory:**
   
   ```cmd
   cd docker
   ```
   
2. **Start all services using Docker Compose:**
   
   ```bash
   docker compose -f docker-compose.yml up -d
   ```
   
   > The `-d` flag runs containers in detached mode (background)

3. **Wait for all containers to start.** You can check the status with:
   
   ```bash
   docker compose ps
   ```
   
   You should see:
   - `fastapi` - Running
   - `nginx` - Running
   - `mongodb` - Running (healthy)

4. **View logs to ensure everything is running correctly:**
   
   ```bash
   docker compose logs -f
   ```
   
   Press `Ctrl+C` to stop viewing logs


---

## Available Services

Once running, you'll have access to:

| Service | URL | Port | Description |
|---------|-----|------|-------------|
| **API (via Nginx)** | http://localhost | 80 | Main API endpoint (proxied through Nginx) |
| **FastAPI Direct** | http://localhost:5000 | 5000 | Direct access to FastAPI (bypassing Nginx) |
| **MongoDB** | `mongodb:27017` | 27017 | Internal Compose network |
| **API Documentation** | http://localhost/docs | 80 | Interactive Swagger UI |


---

## Common Docker Commands

### Starting and Stopping

**Stop all containers:**
```bash
docker compose down
```

**Stop and remove all data (volumes):**
```bash
docker compose down -v
```

**Start containers:**
```bash
docker compose up -d
```

**Restart all containers:**
```bash
docker compose restart
```

**Restart a specific service:**
```bash
docker compose restart fastapi
```

### Viewing Logs

**View logs for all services:**
```bash
docker compose logs -f
```

**View logs for a specific service:**
```bash
docker compose logs -f fastapi
docker compose logs -f mongodb
docker compose logs -f nginx
```

**View last 100 lines of logs:**
```bash
docker compose logs --tail=100 fastapi
```

### Rebuilding

**Rebuild containers after code changes:**
```bash
docker compose up -d --build
```

**Rebuild a specific service:**
```bash
docker compose up -d --build fastapi
```

### Checking Status

**Check container status:**
```bash
docker compose ps
```

**Check container resource usage:**
```bash
docker stats
```
