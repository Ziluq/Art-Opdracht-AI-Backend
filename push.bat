@echo off
rem Build the backend and frontend images and push them to Docker Hub. Log in first: docker login
rem Other machines then only need docker-compose.yml and .env: docker compose pull && docker compose up -d
set BACKEND=jsimons/art-ai-backend:latest
set FRONTEND=jsimons/art-ai-frontend:latest
docker build -t %BACKEND% . || exit /b 1
docker build -t %FRONTEND% FrontEnd || exit /b 1
docker push %BACKEND% || exit /b 1
docker push %FRONTEND% || exit /b 1
