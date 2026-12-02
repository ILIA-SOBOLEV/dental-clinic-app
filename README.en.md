# Dental Clinic Management App

🇷🇺 [Русская версия](README.md)

A web application for a small dental clinic: patient records, visits with automatic totals, printable receipts and contracts, an appointment book, and online booking through a Telegram bot with reminders. It replaces a legacy Microsoft Access program; the price list (237 services) was migrated from it.

## Features

**Clinic app (browser)**
- Patients: profile, search, visit history, upcoming appointments
- Visits: pick services, automatic total, printable receipt
- Service contract generated with the patient's data
- Appointment book by doctor and hour: booked and past slots are blocked, free slots are suggested automatically
- Price list editing; services can be hidden without breaking history
- Password login (passwords stored as hashes), admin / staff roles
- One-click database backup

**Telegram booking bot**
- Choose a doctor, a date and a free time slot
- The patient is automatically added to the clinic database
- Reminder the day before with "Confirm" / "Cancel" buttons
- Confirmed appointments are marked in the book; the admin is notified about cancellations

## Screenshots

| Appointment book | Patient profile |
|---|---|
| ![Schedule](screenshots/01_schedule.png) | ![Patient](screenshots/02_patient.png) |

| Visit and total | Contract |
|---|---|
| ![Visit](screenshots/03_visit.png) | ![Contract](screenshots/04_contract.png) |

| Telegram bot |
|---|
| ![Bot](screenshots/05_bot.png) |

*Screenshots use demo data; all patients are fictional. The interface is in Russian.*

## Tech stack
Python 3, Flask, SQLite, aiogram 3, Jinja2, HTML/CSS/JS

## Setup
```bash
python -m venv venv
venv\Scripts\activate
pip install flask aiogram python-dotenv
python db.py              # create the database and load the price list
python create_user.py     # create an admin user
```
Copy `.env.example` to `.env`, set your bot token and Telegram ID, then run `start.bat` (app and bot together).

**Demo mode** with fictional data: `start_demo.bat`, login `demo` / `demo`.

## Author
Ilia Sobolev — Python apps and Telegram bots for small businesses
