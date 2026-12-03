# EduMinds AI – Flask Web Frontend

A modern web UI for EduMinds AI, built on top of your existing Python backend.
Inspired visually by the *mind-mentor* project (dark theme, sidebar nav, chat
bubbles, card dashboards).

## What's reused (unchanged)

- `ai_engine.py` – emotion detection, counselor & mentor responses, RAG
- `risk_engine.py` – student risk scoring
- `database_manager.py` – SQLite schema, users, mood, chats, mentors, resources
- `camera_emotion.py` – wrapped via file upload (live cam stays in desktop app)
- `semantic_retriever.py`, `config.py`, `dataset.json`, `eduminds.db`

## What's new

```
web/
├── app.py                    Flask app factory + entry point
├── routes/
│   ├── auth.py               /login /register /logout
│   ├── student.py            /student/*  (dashboard, chat, mood, profile, …)
│   ├── counselor.py          /counselor/*
│   └── admin.py              /admin/*
├── templates/
│   ├── base.html             Sidebar layout, dark theme, Tailwind CDN
│   ├── login.html, register.html
│   ├── partials/             sidebar.html, topbar.html
│   ├── student/              dashboard, chat, mentors, resources, profile
│   ├── counselor/            dashboard, chat
│   └── admin/                dashboard
├── static/
│   ├── css/styles.css        Custom polish on top of Tailwind
│   └── js/app.js, chat.js    Sidebar toggle, mood, chat send, file upload
├── requirements-web.txt      Flask only — your other deps already cover ML
└── README_WEB.md             this file
```

## Run

From the **root of your EduMinds repo** (the folder containing `main.py`,
`ai_engine.py`, `database_manager.py`):

```bash
pip install -r web/requirements-web.txt
python -m web.app
```

Open http://127.0.0.1:5000

- Log in using your provisioned credentials.

## The desktop app still works

`python main.py` continues to launch the original Tkinter app — nothing in your
existing files was modified.

## Webcam emotion

The browser version uses **photo upload** (`/student/emotion/upload`) instead
of a live camera feed. If your `camera_emotion.py` exposes a
`detect_from_image(path)` function it will be called automatically; otherwise
the endpoint returns a friendly fallback. Live webcam stays in the desktop app.

## Deploying

For a quick demo: any host that runs Python (Render, Railway, PythonAnywhere,
or just a VM with `gunicorn web.app:app`).

```bash
pip install gunicorn
gunicorn web.app:app -b 0.0.0.0:8000
```

> Set `EDUMINDS_SECRET` env var in production for the Flask session key.
