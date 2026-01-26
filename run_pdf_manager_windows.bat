@echo off
setlocal enabledelayedexpansion

REM ==== CONFIG ====
set IMAGE=docker.io/abijith113/pdf-manager:latest
set CONTAINER_NAME=pdf-manager
set PORT=8443

echo.
echo ============================
echo   PDF Manager (Docker Run)
echo ============================
echo Image: %IMAGE%
echo Port : %PORT%
echo.

REM Check Docker
docker version >nul 2>&1
if errorlevel 1 (
  echo ERROR: Docker is not installed or not running.
  echo Install Docker Desktop and start it, then retry.
  pause
  exit /b 1
)

REM Pull latest
echo Pulling latest image...
docker pull %IMAGE%
if errorlevel 1 (
  echo ERROR: Failed to pull image: %IMAGE%
  pause
  exit /b 1
)

REM Stop/remove existing container if any
docker ps -a --format "{{.Names}}" | findstr /i "%CONTAINER_NAME%" >nul
if %errorlevel%==0 (
  echo Stopping existing container %CONTAINER_NAME%...
  docker stop %CONTAINER_NAME% >nul 2>&1
  echo Removing existing container %CONTAINER_NAME%...
  docker rm %CONTAINER_NAME% >nul 2>&1
)

REM Run (Windows: prefer port mapping over host-network)
echo Starting container on http://localhost:%PORT% ...
docker run --name %CONTAINER_NAME% --rm -p %PORT%:%PORT% %IMAGE%
if errorlevel 1 (
  echo ERROR: Container failed to start.
  pause
  exit /b 1
)

endlocal
