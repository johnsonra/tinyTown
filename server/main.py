"""Tiny Town – FastAPI server entry point."""
import socketio
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.game.events import register_events

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
app = FastAPI()

register_events(sio)

# Mount Socket.IO at /socket.io
socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

# Serve frontend
app.mount("/", StaticFiles(directory="static", html=True), name="static")
