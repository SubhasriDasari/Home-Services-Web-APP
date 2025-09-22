import uvicorn
from main import app

if __name__ == "__main__":
    print("🚀 Starting ServiceHub - Home Services Booking Platform")
    print("📍 Running on: http://localhost:8000")
    print("📖 Documentation: http://localhost:8000/docs")
    print("\n💡 To stop the server, press Ctrl+C")
    print("-" * 50)

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
