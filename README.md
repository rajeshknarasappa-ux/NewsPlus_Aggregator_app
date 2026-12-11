# NewsPulse — Personalized News Aggregator App

A responsive personalized news aggregator built with **HTML, CSS, JavaScript, Python Flask, and SQLite**.

## Features

- **Live News Fetching**: Automatically fetches recent news articles from reliable RSS feeds across 8 categories (**Technology**, **Sports**, **Politics**, **Education**, **Entertainment**, **Business**, **Health**, and **Science**).
- **Refresh News & Loading/Error States**: Manual **Refresh News** button, loading spinner, and friendly error banner with retry.
- **Categories & Search**: Filter by category or search headlines, descriptions, and sources by keyword.
- **Select Interests & Personalized Feed**: Choose favourite categories and view a personalized news feed.
- **Saved News**: Bookmark articles to read later, stored in SQLite.
- **Responsive Blue & White UI**: Clean card layout with article thumbnails, fallback image support, and an article preview modal.

## Setup & Run

```bash
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.
