# 🚕 Mangalore Taxi – Online Taxi Booking System

Mangalore Taxi is a web-based taxi booking platform designed to make local and outstation travel easier and more convenient. Customers can book taxi services, while administrators can manage and monitor bookings through an admin dashboard.

## ✨ Features

- User-friendly and responsive interface
- Online taxi booking
- Local and outstation travel booking
- Customer booking management
- Admin dashboard
- WhatsApp contact integration
- Email notifications
- MongoDB database integration
- Easy booking management

## 🛠️ Technologies Used

| Category | Technologies |
|---|---|
| Frontend | HTML5, CSS3, JavaScript |
| Backend | Python, Flask |
| Database | MongoDB Atlas |
| Communication | WhatsApp Integration, Email |
| Version Control | Git, GitHub |

## 📂 Project Structure

```text
MangaloreTaxi/
│
├── server.py
├── index.html
├── admin.html
├── requirements.txt
├── README.md
│
├── css/
│   ├── style.css
│   └── admin.css
│
├── js/
│   ├── app.js
│   └── admin.js
│
└── assets/
    └── Images and other resources
```

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.x
- MongoDB Atlas account
- Git

### 1. Clone the Repository

```bash
git clone YOUR_REPOSITORY_URL
```

### 2. Navigate to the Project Directory

```bash
cd MangaloreTaxi
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate the Virtual Environment

**Windows:**

```bash
venv\Scripts\activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure Environment Variables

Create a `.env` file in the root directory and configure the required environment variables.

Example:

```env
MONGODB_URI=your_mongodb_connection_string
SECRET_KEY=your_secret_key
```

Use the exact variable names required by `server.py`.

### 7. Run the Application

```bash
python server.py
```

### 8. Open in Browser

Open the local URL displayed in the terminal.

Example:

```text
http://127.0.0.1:5000
```

## 🔐 Security

- Keep database credentials secure.
- Do not upload `.env` files to GitHub.
- Use environment variables for sensitive configuration.
- Protect the admin dashboard with appropriate authentication.

## 🚀 Future Enhancements

- Online payment integration
- Live vehicle tracking
- Customer booking history
- Automated booking notifications
- Improved mobile experience

## 👨‍💻 Project

**Project Name:** Mangalore Taxi

**Category:** Web Application

**Backend Framework:** Flask

**Database:** MongoDB Atlas

---

⭐ If you find this project useful, feel free to explore and contribute!

