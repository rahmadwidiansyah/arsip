#!/bin/sh
set -e

MODE="${1:-${RUN_MODE:-web}}"

case "$MODE" in
    web)
        echo "Entrypoint: menjalankan FastAPI web app"
        shift
        exec python run.py "$@"
        ;;
    worker)
        echo "Entrypoint: menjalankan worker job"
        shift
        exec python -m src.worker "$@"
        ;;
    check)
        echo "Entrypoint: pemeriksaan modul"
        exec python -m compileall -q src run.py
        ;;
    shell|sh|bash)
        echo "Entrypoint: menjalankan shell"
        shift
        exec "${@:-sh}"
        ;;
    *)
        echo "Entrypoint: mode tidak dikenal '$MODE', menjalankan perintah langsung"
        exec "$@"
        ;;
esac
