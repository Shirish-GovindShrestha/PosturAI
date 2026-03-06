# PosturAI

AI-powered physiotherapy exercise tracker with real-time pose detection, rep counting, and form feedback.

## Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running

## Quick Start (from GitHub)

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/PosturAI.git
cd PosturAI/PosturAI
```

### 2. Create your environment file

```bash
cp .env.example .env
```

Edit `.env` and fill in your values (or leave defaults for local testing).

### 3. Build and run

```bash
docker-compose up --build -d
```

### 4. Create a superuser

```bash
docker-compose exec web python manage.py createsuperuser
```

### 5. Open the app

Go to **http://localhost** in your browser.

---

## Quick Start (from Docker Hub)

If you don't want to build from source:

### 1. Create a project folder

```
PosturAI/
├── docker-compose.yaml
├── .env
└── nginx/
    └── default.conf
```

### 2. Use the `docker-compose.hub.yaml` as your `docker-compose.yaml`

Update the `image:` field with the Docker Hub image name.

### 3. Create `.env` from `.env.example` and fill in values.

### 4. Copy `nginx/default.conf` from this repo.

### 5. Run

```bash
docker-compose up -d
```

---

## Useful Commands

| Action                     | Command                                                    |
| -------------------------- | ---------------------------------------------------------- |
| View logs                  | `docker-compose logs -f`                                   |
| View web logs only         | `docker-compose logs -f web`                               |
| Stop all services          | `docker-compose down`                                      |
| Stop + delete all data     | `docker-compose down -v`                                   |
| Rebuild after code changes | `docker-compose up --build -d`                             |
| Create superuser           | `docker-compose exec web python manage.py createsuperuser` |
| Open Django shell          | `docker-compose exec web python manage.py shell`           |

## Tech Stack

- **Backend:** Django 5.2, Django REST Framework
- **Database:** PostgreSQL 16
- **Web Server:** Nginx + Gunicorn
- **AI/ML:** ONNX Runtime, MediaPipe Pose
- **Voice Feedback:** ElevenLabs TTS
- **Containerisation:** Docker, Docker Compose
