Here is the complete **`README.md`** guide. Save this file as `README.md` inside your project folder for step-by-step instructions on setting up, running, and using the entire system today.

---

# 📱 Student Messenger — Direct Android SIM SMS System

A fast, zero-cost (**Rs. 0**) web-based SMS management platform and Android companion gateway. Send personalized bulk or group SMS (`{{student_name}}`, `{{class_name}}`) in English, Sinhala, or Tamil directly through your own Android phone and SIM card.

* **Backend & Web Dashboard:** Python 3.11+, Django 5, Django Ninja REST API, Tailwind CSS, HTMX, Alpine.js
* **Database (Triple-Mode Switch):** Local PostgreSQL, Supabase Cloud PostgreSQL, or instant SQLite fallback
* **Android Companion App:** React Native 0.74 (TypeScript) + Kotlin Native `SmsManager` Bridge (Dual-SIM + Multipart SMS + Foreground WakeLock Service)

---

## 🛠️ 1. Prerequisites (Windows PC)

Make sure you have the following installed on your Windows PC:
1. **Python 3.11 or 3.12** — [Download Python](https://www.python.org/downloads/) *(Check **"Add python.exe to PATH"** during installation)*
2. **Node.js (v18 or v20 LTS)** — [Download Node.js](https://nodejs.org/)
3. **PostgreSQL** *(Optional if using Supabase or SQLite)* — [Download PostgreSQL](https://www.postgresql.org/download/windows/)
4. **Android Studio & SDK Platform-Tools (`adb`)** *(Required only to compile the APK on your PC)* — [Download Android Studio](https://developer.android.com/studio)

---

## ⚡ 2. Generate the Project (30 Seconds)

1. Create a new folder on your PC:
   ```powershell
   mkdir C:\student-messenger
   cd C:\student-messenger
   ```
2. Save the PowerShell script from the previous step as **`setup_student_messenger.ps1`** inside `C:\student-messenger`.
3. Run the script in PowerShell to generate all backend, frontend, and Android files:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup_student_messenger.ps1
   ```

---

## 🗄️ 3. Choose Your Database Mode (`backend/.env`)

Open **`backend/.env`** in Notepad or VS Code and set `DB_MODE` to one of the three options:

### Option A: Local PostgreSQL (Default for Offline/Local PC)
1. Open **pgAdmin** or **SQL Shell (`psql`)** and create the database:
   ```sql
   CREATE DATABASE student_messenger;
   ```
2. In `backend/.env`:
   ```ini
   DB_MODE=local
   LOCAL_DB_NAME=student_messenger
   LOCAL_DB_USER=postgres
   LOCAL_DB_PASSWORD=your_postgres_password
   LOCAL_DB_HOST=127.0.0.1
   LOCAL_DB_PORT=5432
   ```

### Option B: Supabase Cloud PostgreSQL (Free Cloud Database)
1. Create a free project at [supabase.com](https://supabase.com).
2. Go to **Project Settings → Database → Connection String → URI**.
3. In `backend/.env`:
   ```ini
   DB_MODE=supabase
   SUPABASE_DATABASE_URL=postgresql://postgres.[project-ref]:[your-password]@aws-0-[region].pooler.supabase.com:5432/postgres
   ```

### Option C: Instant Zero-Setup SQLite (Fastest for Immediate Testing)
If you want to test the dashboard right now before configuring PostgreSQL:
```ini
DB_MODE=sqlite
```

---

## 🖥️ 4. Start the Web Dashboard

### Method 1: One-Click Batch File
Double-click **`start_backend.bat`** in your project folder. It will automatically:
* Create the Python virtual environment (`venv`)
* Install all requirements
* Run database migrations
* Start the server on `http://0.0.0.0:8000`

### Method 2: Manual PowerShell Commands
```powershell
cd C:\student-messenger\backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations core
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

👉 **Open your browser to:** **`http://localhost:8000`**

*(Optional: Create an admin superuser if you want to use `/admin`:)*
```powershell
python manage.py createsuperuser
```

---

## 📲 5. Build & Install the Android App

1. Enable **Developer Options** and **USB Debugging** on your Android phone, then plug it into your PC via USB.
2. In PowerShell at `C:\student-messenger`, run the Android Gradle initializer script:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\init_android_gradle.ps1
   ```
   *(This downloads the official React Native 0.74 Gradle wrapper and injects your custom Kotlin Dual-SIM SMS Engine.)*
3. Install and launch the app on your phone:
   ```powershell
   cd C:\student-messenger\android-app
   npx react-native run-android
   ```

### How to Build a Standalone APK File (No USB Needed Afterwards)
To generate an `.apk` file you can copy to your phone anytime:
```powershell
cd C:\student-messenger\android-app\android
.\gradlew assembleDebug
```
Your installable APK will be inside:
`android-app\android\app\build\outputs\apk\debug\app-debug.apk`

---

## 🔗 6. Connect Your Phone (3 Connection Modes)

Open the **Student Messenger Gateway** app on your Android phone. You can switch between 3 connection modes in **1 tap**:

### Mode 1: Local Wi-Fi Mode (Recommended at Home/Office)
1. Connect your PC and Android phone to the same Wi-Fi router (or turn on your phone's Mobile Hotspot and connect your PC to it).
2. Look at the top of your Web Dashboard (`http://localhost:8000`) to see your **PC LAN IP** (e.g., `http://192.168.1.105:8000`).
3. In the Android app, select **Local Wi-Fi**, type `http://192.168.1.105:8000`, and tap **🔗 1-Tap Pair Device**.

### Mode 2: USB Cable Mode (Works Without Wi-Fi or Internet)
1. Plug your phone into your PC with a USB cable.
2. Run this command in PowerShell on your PC:
   ```powershell
   adb reverse tcp:8000 tcp:8000
   ```
3. In the Android app, select **USB Cable** (`http://127.0.0.1:8000`) and tap **🔗 1-Tap Pair Device**.

### Mode 3: Remote Mode via Free Cloudflare Tunnel (When Away from PC)
1. Install Cloudflare Tunnel on your Windows PC:
   ```powershell
   winget install --id Cloudflare.cloudflared
   ```
2. Expose your local Django server to a secure public HTTPS URL:
   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```
3. Copy the `https://xxxx-xxxx.trycloudflare.com` link shown in PowerShell, paste it into **Remote URL** in the Android app, and tap **🔗 1-Tap Pair Device**.

---

## 🚀 7. Sending Your First SMS Campaign

1. **On the Android App:**
   * Tap **Grant SMS & SIM Permissions** if prompted.
   * Select **SIM 1** or **SIM 2**.
   * Tap **▶ START SENDER ENGINE** (The button turns red and starts a Foreground Service so Android won't kill the app).
2. **On the Web Dashboard (`http://localhost:8000`):**
   * Go to **Students & CSV** and add your own phone number as a test student, or upload a CSV file.
   * Go to **Dashboard** or **Composer & Queue**.
   * Type a message:
     ```text
     Hi {{student_name}}, reminder that {{class_name}} starts at 3:30 PM today!
     ```
   * Click **🚀 Send Now**.
3. Watch the **Live Queue Progress** bar update automatically every 2 seconds as your phone sends the SMS!

---

## 📄 8. Sample CSV Format for Bulk Student Import

Create a file named `students.csv` in Excel or Notepad with these columns:

```csv
full_name,phone,class_name
Kasun Perera,0771234567,2026 A/L Physics
Nimali Silva,0719876543,2026 A/L Physics
Ruwan Fernando,+94701122334,2027 Theory
```
* Phone numbers like `0771234567`, `771234567`, `077-123-4567`, and `+94771234567` are **automatically normalized** to `+94771234567`.
* Duplicate phone numbers are automatically updated without creating duplicate rows.
* Groups are automatically created from the `class_name` column!

---

## 🔧 9. Troubleshooting

* **Phone cannot connect over Local Wi-Fi (`Connection error`):**
  Windows Firewall may be blocking port `8000` on private networks. Run PowerShell as **Administrator** once and run:
  ```powershell
  New-NetFirewallRule -DisplayName "Student Messenger Port 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
  ```
* **Xiaomi / Redmi / Oppo / Vivo phones fail to send SMS:**
  Go to Android **Settings → Additional Settings → Developer Options** and enable **"Install via USB"** and **"USB Debugging (Security Settings)"**, and ensure **Send SMS** permission is set to "Always Allow" in App Info.
* **Run Automated Backend Tests (Never sends real SMS):**
  ```powershell
  cd C:\student-messenger\backend
  .\venv\Scripts\activate
  python manage.py test
  ```"# student-messenger" 
