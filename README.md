# 🚌 CoachDeck

A lightweight, **offline-first** web application built to manage seat assignments for a private fleet (bus and van) over a local area network (LAN).

> **Note on Language:** The codebase, database schema, tests, and documentation are in **English**, while the user interface (UI) is in **Portuguese (PT-BR)** as the application is built for daily operational use by a Brazilian staff.

![CoachDeck Demo](docs/demo.gif)

## 🎯 The Problem & Solution
Managing seat allocations across multiple workstations using spreadsheets or paper often leads to double-bookings and outdated lists. **CoachDeck** replaces manual tracking with an interactive visual seat map hosted on a local machine, accessible simultaneously by ~5 computers on the same network—with **zero internet dependency**.

## ✨ Key Features
- **Vehicle & Trip Selection:** Switch between Bus and Van layouts across different dates/shifts with real-time occupancy counters.
- **Interactive Seat Map:** Visual representation of each vehicle's physical layout (including the selectable driver-side front seat, aisle, and numbered rows) built with CSS Grid.
- **Concurrency Control:** Powered by PostgreSQL `UNIQUE` constraints and HTTP `409 Conflict` handling to prevent race conditions when two operators attempt to book the same seat simultaneously.
- **Atomic Seat Transfers:** Move passengers between seats safely within a single database transaction.
- **100% Offline Architecture:** All frontend assets (Bootstrap 5 CSS/JS, icons) are bundled locally—no external CDNs.
- **Print-Ready Passenger List:** Clean `@media print` stylesheet for quick physical manifests.

## 🛠️ Tech Stack
- **Backend:** Python 3.11+, Flask, SQLAlchemy, Waitress (WSGI)
- **Database:** PostgreSQL 15+ (Psycopg 3)
- **Frontend:** HTML5, Jinja2, Vanilla JS, Bootstrap 5 (Local bundle)
- **Testing:** Pytest

## 🏗️ Architecture Highlights
- **LAN Deployment:** Runs as a background service on a central host with a static local IP (`0.0.0.0:5000`), allowing browser-based access from any workstation on the intranet.
- **Offline Dependency Management:** Designed for air-gapped environments using pre-downloaded Python wheels (`pip download` / `pip install --no-index`).

## 🚀 Running Locally

### Prerequisites
- Python 3.11+
- PostgreSQL 15+

### Setup
1. **Clone the repository:**
```bash
git clone [https://github.com/your-username/coachdeck.git](https://github.com/your-username/coachdeck.git)
cd coachdeck
```

2. **Create a virtual environment and install dependencies:**
  ```bash
  python -m venv venv
  source venv/bin/activate  # On Windows: venv\Scripts\activate
  pip install -r requirements.txt
  ```

3. **Configure environment variables:**
  ```bash
  cp .env.example .env
  ```

4. **Initialize and seed the database:**
  ```bash
  python seed.py
  ```

5. **Run the application:**
  ```bash
  waitress-serve --host=0.0.0.0 --port=5000 app:app
  ```
Access the app at `http://localhost:5000`.

## 🧪 Running Tests
  ```bash
  pytest
  ```

## 📄 License
This project is licensed under the MIT License.
