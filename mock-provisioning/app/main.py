from fastapi import FastAPI

app = FastAPI(title="Sri-Care mock-provisioning")

@app.get("/health")
def health():
    return {"service": "mock-provisioning", "status": "ok", "phase": "infrastructure"}
