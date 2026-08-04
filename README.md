# 🚀 Command Hub

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![PyQt6](https://img.shields.io/badge/PyQt6-GUI-green)
![License](https://img.shields.io/badge/License-MIT-yellow)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-orange)


A modern **Command Manager** built with **Python** and **PyQt6**.

Command Hub helps you organize frequently used commands into categories and copy them to your clipboard with a single click.

Perfect for:

* 💻 Software Developers
* 🛠 Embedded Engineers
* ☁ DevOps Engineers
* 🐍 Python Developers
* ⚙ Linux Users
* 🚗 Automotive Engineers
* Anyone who frequently reuses terminal commands

---

# ✨ Features

* Custom borderless modern UI
* Create unlimited command categories
* Add unlimited commands
* Search commands instantly
* One-click copy to clipboard
* Automatically saves everything in JSON
* Lightweight and fast
* No database required

---

# 📂 Project Structure

```
CommandHub/
│
├── main.py               # Main application
├── commands.json         # Stores all categories and commands
├── README.md
└── requirements.txt
```

---

# 🖥 Requirements

* Python 3.10 or later
* Windows / Linux / macOS

---

# Step 1 – Install Python

Download Python from

https://www.python.org/downloads/

During installation make sure you enable

```
✓ Add Python to PATH
```

Verify installation

```bash
python --version
```

or

```bash
python3 --version
```

---

# Step 2 – Download the Project

Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/CommandHub.git
```

or simply download the ZIP file and extract it.

Open the project folder.

---

# Step 3 – Create a Virtual Environment (Recommended)

Windows

```bash
python -m venv venv
```

Linux / macOS

```bash
python3 -m venv venv
```

---

# Step 4 – Activate the Virtual Environment

### Windows

```bash
venv\Scripts\activate
```

### PowerShell

```powershell
.\venv\Scripts\Activate.ps1
```

### Linux / macOS

```bash
source venv/bin/activate
```

After activation you should see

```
(venv)
```

before your terminal path.

---

# Step 5 – Install Dependencies

```bash
pip install PyQt6
```

or

```bash
pip install -r requirements.txt
```

Example `requirements.txt`

```
PyQt6
```

---

# Step 6 – Run the Application

```bash
python main.py
```

or

```bash
python3 main.py
```

The application window will open.

---

# How to Use

## 1. Create a Category

Click

```
+ Category
```

Example

```
Git
Linux
Python
Docker
AUTOSAR
Windows
ADB
```

---

## 2. Select the Category

Click on the category from the left panel.

---

## 3. Add Commands

Click

```
+ Command
```

Enter

```
Command Name
```

Example

```
Git Pull
```

Enter

```
Command
```

Example

```bash
git pull origin main
```

---

## 4. Copy Commands

Simply click the command button.

The command is automatically copied to your clipboard.

Paste it anywhere using

```
Ctrl + V
```

---

## 5. Search Commands

Use the search bar to instantly filter commands inside the selected category.

---

# Data Storage

All commands are stored locally inside

```
commands.json
```

Example

```json
{
  "Git": [
    {
      "name": "Clone",
      "command": "git clone <url>"
    },
    {
      "name": "Pull",
      "command": "git pull"
    }
  ]
}
```

No internet connection is required.

No cloud storage is used.

Everything remains on your computer.

---

# Technologies Used

* Python
* PyQt6
* JSON
* Qt Widgets

---

# Customization Ideas

You can easily extend this project by adding:

* Dark / Light Theme
* Command Editing
* Delete Commands
* Delete Categories
* Export to JSON
* Import JSON
* SQLite Database
* Keyboard Shortcuts
* Favorites
* Recently Used Commands
* Multi-line Commands
* Syntax Highlighting
* Icons
* System Tray Support
* Global Hotkeys

---

# Common Errors

## "python is not recognized"

Python is either not installed or not added to PATH.

Reinstall Python and enable

```
Add Python to PATH
```

---

## "No module named PyQt6"

Install PyQt6

```bash
pip install PyQt6
```

---

## Commands are not saved

Ensure the application has permission to create

```
commands.json
```

inside the project directory.

---

# Future Improvements

* Drag-and-drop categories
* Import/Export commands
* Cloud synchronization
* Command history
* Multiple themes
* Tag support
* Command descriptions
* Keyboard navigation
* Portable executable build

---

# Contributing

Contributions are welcome!

Feel free to fork the repository, create a new branch, improve the project, and submit a Pull Request.

---

# License

This project is released under the MIT License.

You are free to use, modify, and distribute it.

---

# Support

If this project helped you, consider giving it a ⭐ on GitHub.

It helps others discover the project and supports future development.