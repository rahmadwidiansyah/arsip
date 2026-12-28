import os

import uvicorn

if __name__ == "__main__":
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "8000"))
    reload = os.environ.get("APP_RELOAD", "false").lower() in {"1", "true", "yes"}
    print(f"Menjalankan OCR Arsip Web App di http://{host}:{port} ...")
    uvicorn.run("src.app:app", host=host, port=port, reload=reload)
