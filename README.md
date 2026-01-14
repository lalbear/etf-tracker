# Intelligent Cross-Border Natural Gas ETF Tracker

Automated system to track the daily "Net Contract Exposure" of Natural Gas ETFs (BOIL, KOLD, UNG, HNU, HND).

## Setup Guide

### 1. Google Cloud Setup (Critical)
**Step A: Create Project & Enable APIs**
1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g., "ETF-Tracker").
3. Search for **"Google Sheets API"** -> Click **Enable**.
4. Search for **"Google Drive API"** -> Click **Enable**.

**Step B: Create Service Account (Your Screenshot)**
1. Go to **IAM & Admin** > **Service Accounts**.
2. Click **Create Service Account**.
3. **Fill the fields:**
   - **Service account name**: `etf-tracker-bot` (or anything you like).
   - **Service account ID**: (Leave auto-generated).
   - **Description**: "Updates the ETF Tracker Google Sheet daily."
4. Click **Create and Continue**.
5. **Grant this service account access to project**: You can skip this (Select "Continue" or "Done"). We handle access by sharing the specific sheet.
6. Click **Done**.

**Step C: Generate Key**
1. Click on the email of the service account you just created.
2. Go to the **Keys** tab.
3. Click **Add Key** > **Create new key**.
4. Select **JSON** and click **Create**.
5. A file (e.g., `etf-tracker-xxxx.json`) will download. **This is your Check `service_account.json`**. 

### 2. Google Sheet Setup
1. Create a new Google Sheet named **"Natural Gas ETF Tracker"**.
2. Open the downloaded JSON key file and find the `"client_email"` field (it looks like `etf-tracker-bot@...iam.gserviceaccount.com`).
3. Click **Share** in your Google Sheet.
4. Paste that email and give it **Editor** access.

### 3. Deploy to GitHub
**You must create the repository first to access Settings.**

1. Go to [GitHub.com](https://github.com/new) and create a new repository named `etf-tracker`.
2. Run these commands in your *terminal* (where your code is):
```bash
git init
git add .
git commit -m "Initial release of ETF Tracker"
git branch -M main
# INVALID: git remote add origin <YOUR_GITHUB_REPO_URL>
# Replace the above line with your actual URL, e.g.:
# git remote add origin https://github.com/lalbear/etf-tracker.git
git push -u origin main

### 4. GitHub Secrets
**Once the code is pushed and the repo exists:**

1. Go to your new repository page on GitHub.
2. Click on **Settings** (top right tab of the repo).
3. On the left sidebar, click **Secrets and variables** > **Actions**.
4. Click **New repository secret**.
5. **Name**: `GCP_SA_KEY`
6. **Secret**: 
   - Open your downloaded JSON file (`etf-tracker-484304-64c2c00d7d5e.json`) with a text editor.
   - Copy the **entire** content (starting with `{` and ending with `}`).
   - Paste it into the Secret box.
7. Click **Add secret**.