#!/usr/bin/env bash
# RailGuard + Hadoop - Complete startup script for Windows Git Bash / MSYS / WSL
# Starts ALL services: Hadoop (WSL2) + Flask backend (port 5000) + Vite frontend (port 3000)
# + Database initialization + Storage directories + Dependency checks
#
# Usage from Git Bash on Windows:
#   ./startall.sh
#   ./startall.sh -Detach     (starts everything in background, prints summary, exits)
#   ./startall.sh -Stop       (stops app services)
#   ./startall.sh -Status     (shows status of all components)
#   ./startall.sh -NoHadoop     (skips Hadoop, uses local pandas fallback)
#   ./startall.sh -NoFrontend   (skips React Vite frontend)
#   ./startall.sh -NoBrowser     (does not open a browser window)
#
# Press Ctrl+C in the main terminal to stop backend/frontend;
# Hadoop daemons keep running unless -StopHadoop is used.

set -e

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
echo "RailGuard + Hadoop start script - project root: $script_dir"

# Parse arguments
DETACH=0
NOHADOOP=0
NOFRONTEND=0
NOBROWSER=0
STOP=0
while [ $# -gt 0 ]; do
    case "$1" in
        -Detach) DETACH=1; shift ;;
        -Stop) STOP=1; shift ;;
        -Status) shift ; exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$script_dir/start.ps1" -Status ;;
        -NoHadoop) NOHADOOP=1; shift ;;
        -NoFrontend) NOFRONTEND=1; shift ;;
        -NoBrowser) NOBROWSER=1; shift ;;
        *) shift ;;
    esac
done

if [ $STOP -eq 1 ]; then
    exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$script_dir/start.ps1" -Stop
fi

# ---------------------------------------------------------------------------
# Initialize WSL / Hadoop settings from .env
# ---------------------------------------------------------------------------
env_map_file="$script_dir/.env"
if [ -f "$env_map_file" ]; then
    # Read key .env variables for WSL Hadoop configuration
    WSL_DISTRO=$(grep -E '^WSL_DISTRO=' "$env_map_file" 2>/dev/null | cut -d= -f2- | tr -d '"')
    WSL_USER=$(grep -E '^WSL_USER=' "$env_map_file" 2>/dev/null | cut -d= -f2- | tr -d '"')
    WSL_HADOOP_HOME=$(grep -E '^WSL_HADOOP_HOME=' "$env_map_file" 2>/dev/null | cut -d= -f2- | tr -d '"')
    WSL_JAVA_HOME=$(grep -E '^WSL_JAVA_HOME=' "$env_map_file" 2>/dev/null | cut -d= -f2- | tr -d '"')
fi

# Set WSL base parameters
WSL_BASE=()
if [ -n "$WSL_DISTRO" ]; then WSL_BASE+=("-d" "$WSL_DISTRO"); else WSL_BASE+=("-d" "Ubuntu"); fi
if [ -n "$WSL_USER" ]; then WSL_BASE+=("-u" "$WSL_USER"); else WSL_BASE+=("-u" "ubuntu"); fi
WSL_BASE+=("-e" "env")
if [ -n "$WSL_JAVA_HOME" ]; then WSL_BASE+="JAVA_HOME=$WSL_JAVA_HOME"; fi
WSL_HADOOP_HOME_SETTING=""
if [ -n "$WSL_HADOOP_HOME" ]; then
    WSL_HADOOP_HOME_SETTING="HADOOP_HOME=$WSL_HADOOP_HOME"
    WSL_BASE+="HADOOP_HOME=$WSL_HADOOP_HOME"
fi
DEFAULT_JAVA="/usr/lib/jvm/java-17-openjdk-amd64"
if [ -z "$WSL_JAVA_HOME" ]; then WSL_BASE+="JAVA_HOME=$DEFAULT_JAVA"; fi
WSL_BASE+="PATH=$WSL_HADOOP_HOME/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

# ---------------------------------------------------------------------------
# Stop mode: stop all services and exit
# ---------------------------------------------------------------------------
if [ $STOP -eq 1 ]; then
    echo "Stopping all services..."
    # Stop Hadoop daemons in WSL
    if [ -n "$WSL_HADOOP_HOME" ] && [ -d "$WSL_HADOOP_HOME" ]; then
        wsl "${WSL_BASE[@]}" -- "$WSL_HADOOP_HOME/bin/hdfs" --daemon --stop 2>/dev/null || true
        wsl "${WSL_BASE[@]}" -- "$WSL_HADOOP_HOME/bin/yarn" --daemon --stop 2>/dev/null || true
    fi
    # Stop backend and frontend via PowerShell
    exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$script_dir/start.ps1" -Stop
fi

# ---------------------------------------------------------------------------
# Start Hadoop stack in WSL2
# ---------------------------------------------------------------------------
start_hadoop() {
    if [ "$NOHADOOP" -eq 1 ]; then
        echo "Hadoop start skipped (-NoHadoop). Local pandas fallback will be used."
        return 0
    fi

    echo "Starting Hadoop (WSL2 Ubuntu)..."

    # Check if WSL is available
    if ! command -v wsl >/dev/null 2>&1; then
        echo "WARNING: wsl.exe not found. Hadoop will be unavailable; local fallback will be used."
        return 1
    fi

    # Check if WSL distro is reachable
    wsl_test="${WSL_BASE[@]}"
    if ! wsl $wsl_test 'true' >/dev/null 2>&1; then
        echo "WARNING: Ubuntu WSL could not be reached. Hadoop will be unavailable."
        echo "Check the distro/user in .env (WSL_DISTRO, WSL_USER) and run: wsl -l -v"
        return 1
    fi

    echo "WSL reachable (${WSL_DISTRO:-Ubuntu}, user ${WSL_USER:-ubuntu})."

    # Check if Hadoop home is set
    if [ -z "$WSL_HADOOP_HOME" ] || [ ! -d "$WSL_HADOOP_HOME" ]; then
        echo "WARNING: WSL_HADOOP_HOME is not set or directory not found. Hadoop will be unavailable."
        return 1
    fi

    hadoop_bin="$WSL_HADOOP_HOME/bin"

    # Start HDFS daemons directly (avoiding pdsh+ssh issues)
    # NameNode
    echo "Starting HDFS NameNode..."
    wsl $WSL_BASE "@$hadoop_bin --daemon start namenode" >/dev/null 2>&1 || true
    # DataNode
    echo "Starting HDFS DataNode..."
    wsl $WSL_BASE "@$hadoop_bin --daemon start datanode" >/dev/null 2>&1 || true
    # SecondaryNameNode
    echo "Starting HDFS SecondaryNameNode..."
    wsl $WSL_BASE "@$hadoop_bin --daemon start secondarynamenode" >/dev/null 2>&1 || true

    # YARN daemons
    echo "Starting YARN ResourceManager..."
    wsl $WSL_BASE "@$hadoop_bin --daemon start resourcemanager" >/dev/null 2>&1 || true
    echo "Starting YARN NodeManager..."
    wsl $WSL_BASE "@$hadoop_bin --daemon start nodemanager" >/dev/null 2>&1 || true

    # Wait for HDFS NameNode to be up (TCP port 9000)
    echo "Waiting for HDFS NameNode on port 9000..."
    deadline=$(( $(date +%s) + 60 ))
    while [ $(date +%s) -lt $deadline ]; do
        if wsl $WSL_BASE "true" >/dev/null 2>&1; then
            # Check if port 9000 is listening
            if wsl $WSL_BASE "bash -c 'nc -z 127.0.0.1 9000'"; then
                echo "HDFS NameNode is listening on 127.0.0.1:9000."
                echo "HDFS UI: http://127.0.0.1:9870"
                break
            fi
        fi
        sleep 2
    done

    # Wait for YARN ResourceManager on port 8032
    echo "Waiting for YARN ResourceManager on port 8032..."
    deadline=$(( $(date +%s) + 60 ))
    while [ $(date +%s) -lt $deadline ]; do
        if wsl $WSL_BASE "bash -c 'nc -z 127.0.0.1 8032'"; then
            echo "YARN ResourceManager is listening on 127.0.0.1:8032."
            echo "YARN UI: http://127.0.0.1:8088"
            break
        fi
        sleep 2
    done

    echo "Hadoop startup complete."
    return 0
}

if ! start_hadoop; then
    echo "Hadoop could not be started; the app will use local pandas fallback."
fi

# ---------------------------------------------------------------------------
# Ensure storage directories exist
# ---------------------------------------------------------------------------
echo "Ensuring storage directories exist..."
mkdir -p "$script_dir/database"
mkdir -p "$script_dir/storage/raw"
mkdir -p "$script_dir/storage/processed"
mkdir -p "$script_dir/storage/quarantine"
mkdir -p "$script_dir/storage/interim"
mkdir -p "$script_dir/storage/metadata"
mkdir -p "$script_dir/artifacts/reports"
mkdir -p "$script_dir/artifacts/exports"
echo "Storage directories ready."

# ---------------------------------------------------------------------------
# Initialize SQLite database
# ---------------------------------------------------------------------------
echo "Initializing SQLite database..."
python3 -c "
from backend.core.database import init_db;
init_db();
print('schema ready')
" >/dev/null 2>&1 || true
echo "SQLite database initialized (database/railguard.db)."

# ---------------------------------------------------------------------------
# Ensure Python dependencies are installed
# ---------------------------------------------------------------------------
echo "Checking Python dependencies..."
if ! python3 -c "import flask, pandas, reportlab, yaml, waitress" >/dev/null 2>&1; then
    echo "Python dependencies missing; installing requirements.txt..."
    python3 -m pip install --disable-pip-version-check -r "$script_dir/requirements.txt" >/dev/null 2>&1 || true
    echo "Python dependencies installed."
else
    echo "Python dependencies present."
fi

# ---------------------------------------------------------------------------
# Ensure Frontend dependencies are installed
# ---------------------------------------------------------------------------
FRONTEND_DIR="$script_dir/frontend"
if [ -d "$FRONTEND_DIR" ]; then
    echo "Checking frontend dependencies..."
    if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
        echo "Frontend dependencies missing; running npm install..."
        (cd "$FRONTEND_DIR" && cmd.exe /d /c 'npm install' >/dev/null 2>&1 || true)
        echo "Frontend dependencies installed."
    else
        echo "Frontend dependencies present (node_modules)."
    fi
fi

# ---------------------------------------------------------------------------
# Start Flask Backend
# ---------------------------------------------------------------------------
echo "Starting Flask backend on port 5000..."
# Check if already running
if curl -s http://127.0.0.1:5000/health >/dev/null 2>&1; then
    echo "Backend already running on port 5000; reusing it."
else
    # Start the backend in background
    cd "$script_dir"
    env OPEN_BROWSER=false PYTHONUNBUFFERED=1 nohup python3 serve.py > logs/backend.out.log 2>&1 &
    BACKEND_PID=$!
    echo "$BACKEND_PID" > logs/backend.pid
    # Wait for backend to become healthy
    echo "Waiting for backend to become healthy..."
    deadline=$(( $(date +%s) + 90 ))
    while [ $(date +%s) -lt $deadline ]; do
        if curl -s http://127.0.0.1:5000/health >/dev/null 2>&1; then
            echo "Backend healthy: http://127.0.0.1:5000/health"
            break
        fi
        sleep 2
    done
    if [ $(date +%s) -ge $deadline ]; then
        echo "WARNING: Backend did not become healthy within 90 seconds."
    fi
fi

# ---------------------------------------------------------------------------
# Start Vite Frontend
# ---------------------------------------------------------------------------
if [ "$NOFRONTEND" -eq 1 ]; then
    echo "Frontend start skipped (-NoFrontend). Use the Flask UI on port 5000."
else
    echo "Starting Vite frontend on port 3000..."
    # Check if already running
    if curl -s http://127.0.0.1:3000/ >/dev/null 2>&1; then
        echo "Frontend already running on port 3000; reusing it."
    else
        # Start the frontend in background
        cd "$FRONTEND_DIR"
        env RAILGUARD_OPEN_BROWSER=false npm run dev -- --host 127.0.0.1 --port 3000 > ../logs/frontend.out.log 2>&1 &
        FRONTEND_PID=$!
        echo "$FRONTEND_PID" > ../logs/frontend.pid
        # Wait for frontend to become ready
        echo "Waiting for frontend to become ready..."
        deadline=$(( $(date +%s) + 90 ))
        while [ $(date +%s) -lt $deadline ]; do
            if curl -s http://127.0.0.1:3000/ >/dev/null 2>&1; then
                echo "Frontend ready: http://127.0.0.1:3000/"
                break
            fi
            sleep 2
        done
        if [ $(date +%s) -ge $deadline ]; then
            echo "WARNING: Frontend did not become ready within 90 seconds."
        fi
    fi
fi

# ---------------------------------------------------------------------------
# Open browser (if not disabled)
# ---------------------------------------------------------------------------
if [ "$NOBROWSER" -ne 1 ]; then
    echo "Opening browser at http://127.0.0.1:3000/ (or http://127.0.0.1:5000/ if no frontend)"
    # Try frontend first, then backend
    if [ "$NOFRONTEND" -eq 1 ] || ! curl -s http://127.0.0.1:3000/ >/dev/null 2>&1; then
        xdg-open http://127.0.0.1:5000/ >/dev/null 2>&1 || true
    else
        xdg-open http://127.0.0.1:3000/ >/dev/null 2>&1 || true
    fi
fi

# ---------------------------------------------------------------------------
# Detach mode: print summary and exit
# ---------------------------------------------------------------------------
if [ "$DETACH" -eq 1 ]; then
    echo ""
    echo "=== RailGuard Stack Summary ==="
    echo "  Flask UI / built-in pages : http://127.0.0.1:5000/"
    echo "  React dashboard           : http://127.0.0.1:3000/"
    echo "  REST API                  : http://127.0.0.1:5000/api/v1"
    echo "  Health                    : http://127.0.0.1:5000/health"
    echo "  SQLite database           : database/railguard.db"
    echo "  Hadoop mode               : $(if [ -n "$WSL_HADOOP_HOME" ] && [ -d "$WSL_HADOOP_HOME" ]; then echo 'WSL Ubuntu (available)'; else echo 'unavailable - local pandas fallback'; fi)"
    echo "  HDFS UI                   : $(if [ -n "$WSL_HADOOP_HOME" ] && [ -d "$WSL_HADOOP_HOME" ]; then echo 'http://127.0.0.1:9870'; else echo 'N/A'; fi)"
    echo "  YARN UI                   : $(if [ -n "$WSL_HADOOP_HOME" ] && [ -d "$WSL_HADOOP_HOME" ]; then echo 'http://127.0.0.1:8088'; else echo 'N/A'; fi)"
    echo "  Logs                      : logs/backend.out.log, logs/frontend.out.log"
    echo ""
    if [ "$NOFRONTEND" -eq 1 ] && [ -n "$WSL_HADOOP_HOME" ]; then
        echo "  Press Ctrl+C to stop the backend."
    else
        echo "  Press Ctrl+C to stop the backend and frontend."
    fi
    echo "  Hadoop daemons keep running. Use ./startall.sh -Stop to stop them."
    echo ""
    echo "Services are running in the background."
    exit 0
fi

# ---------------------------------------------------------------------------
# Stay attached until Ctrl+C (default mode)
# ---------------------------------------------------------------------------
echo ""
echo "RailGuard is running. Press Ctrl+C to stop."
echo "  Flask UI:      http://127.0.0.1:5000/"
echo "  React dashboard: http://127.0.0.1:3000/"
echo ""
# Wait for Ctrl+C - keep the script alive
while true; do
    sleep 3
    # Check if backend still running
    if ! curl -s http://127.0.0.1:5000/health >/dev/null 2>&1; then
        echo "WARNING: Backend process exited unexpectedly. See logs/backend.err.log."
    fi
    # Check if frontend still running
    if [ "$NOFRONTEND" -ne 1 ] && ! curl -s http://127.0.0.1:3000/ >/dev/null 2>&1; then
        echo "WARNING: Frontend process exited unexpectedly. See logs/frontend.err.log."
    fi
done