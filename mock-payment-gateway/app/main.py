from fastapi import FastAPI

app = FastAPI(title="Sri-Care mock-payment-gateway")

@app.get("/health")
def health():
    return {"service": "mock-payment-gateway", "status": "ok", "phase": "infrastructure"}
