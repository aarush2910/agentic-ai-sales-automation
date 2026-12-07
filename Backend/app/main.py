from fastapi import FastAPI

app = FastAPI(
    title="Agentic AI Sales Automation",
    description="Autonomous multi-channel AI sales automation platform",
    version="0.1.0"
)


@app.get("/")
async def root():
    return {
        "message": "Agentic AI Sales Automation API",
        "version": "0.1.0"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "sales-agent-backend"
    }
