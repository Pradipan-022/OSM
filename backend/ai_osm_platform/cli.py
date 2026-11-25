import uvicorn


def run() -> None:
    uvicorn.run("ai_osm_platform.main:app", host="127.0.0.1", port=8000, reload=True)
