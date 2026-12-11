from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import html
import os
import re
import sqlite3
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "news.db")

# Optional API key from environment variable (never exposed to frontend)
NEWS_API_KEY = os.environ.get("NEWS_API_KEY", "").strip()

CATEGORIES = [
    "Technology",
    "Sports",
    "Politics",
    "Education",
    "Entertainment",
    "Business",
    "Health",
    "Science",
]

RSS_FEEDS = {
    "Technology": [
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab"),
    ],
    "Sports": [
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
    ],
    "Politics": [
        ("BBC Politics", "https://feeds.bbci.co.uk/news/politics/rss.xml"),
    ],
    "Education": [
        ("BBC Education", "https://feeds.bbci.co.uk/news/education/rss.xml"),
    ],
    "Entertainment": [
        ("BBC Entertainment", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
    ],
    "Business": [
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ],
    "Health": [
        ("BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml"),
    ],
    "Science": [
        ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
    ],
}

FALLBACK_IMAGE = "/static/images/fallback.jpg"
MAX_PER_CATEGORY = 20


def get_db_connection():
    """Create a SQLite connection with row access by column name."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create or migrate tables for live news articles, interests, and saved news."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT NOT NULL,
            image_url TEXT NOT NULL,
            source TEXT NOT NULL,
            url TEXT UNIQUE,
            published_at TEXT NOT NULL,
            published_iso TEXT NOT NULL DEFAULT ''
        )
        """
    )

    # Migrate older schema if columns are missing
    existing_cols = {
        row["name"] for row in cursor.execute("PRAGMA table_info(articles)").fetchall()
    }
    if "url" not in existing_cols:
        cursor.execute("ALTER TABLE articles ADD COLUMN url TEXT")
    if "published_iso" not in existing_cols:
        cursor.execute("ALTER TABLE articles ADD COLUMN published_iso TEXT NOT NULL DEFAULT ''")

    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_articles_url ON articles(url) WHERE url IS NOT NULL"
    )
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_articles_title ON articles(title)"
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS interests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL UNIQUE
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL UNIQUE,
            saved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (article_id) REFERENCES articles (id) ON DELETE CASCADE
        )
        """
    )

    conn.commit()
    conn.close()


def clean_html(raw_text):
    """Strip HTML tags and unescape HTML entities."""
    if not raw_text:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_url(url):
    """Remove RSS tracking query parameters to prevent duplicate URLs."""
    if not url:
        return ""
    parsed = urllib.parse.urlsplit(url.strip())
    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
    filtered = [(k, v) for k, v in query_pairs if not k.startswith("at_") and not k.startswith("utm_")]
    clean_query = urllib.parse.urlencode(filtered)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, clean_query, ""))


def parse_pub_date(pub_date_str):
    """Return (iso_string, display_string) in UTC for sorting and display."""
    if not pub_date_str:
        now = datetime.now(timezone.utc)
        return now.isoformat(), now.strftime("%d %b %Y, %H:%M UTC")
    try:
        dt = parsedate_to_datetime(pub_date_str.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.isoformat(), dt_utc.strftime("%d %b %Y, %H:%M UTC")
    except Exception:
        now = datetime.now(timezone.utc)
        return now.isoformat(), pub_date_str.strip()


def extract_image_url(item):
    """Extract a high-resolution thumbnail or media image from an RSS item."""
    media_ns = "{http://search.yahoo.com/mrss/}"
    for tag in (f"{media_ns}thumbnail", f"{media_ns}content"):
        el = item.find(tag)
        if el is not None and el.attrib.get("url"):
            url = el.attrib["url"].strip()
            # Upgrade BBC 240px thumbnails to 624px for crisp card display
            return url.replace("/ace/standard/240/", "/ace/standard/624/")

    enclosure = item.find("enclosure")
    if enclosure is not None and enclosure.attrib.get("url"):
        if "image" in enclosure.attrib.get("type", "image"):
            return enclosure.attrib["url"].strip()

    desc_raw = item.findtext("description") or ""
    match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', desc_raw, re.IGNORECASE)
    if match:
        return match.group(1).strip()

    return FALLBACK_IMAGE


def fetch_rss_category(category):
    """Fetch and parse up to MAX_PER_CATEGORY recent articles for one category."""
    articles = []
    for source_name, feed_url in RSS_FEEDS.get(category, []):
        req = urllib.request.Request(feed_url, headers={"User-Agent": "NewsPulse/2.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_bytes = resp.read()

        root = ET.fromstring(xml_bytes)
        per_feed_limit = MAX_PER_CATEGORY if len(RSS_FEEDS.get(category, [])) == 1 else 12
        items = root.findall("./channel/item")[:per_feed_limit]

        for item in items:
            title = clean_html(item.findtext("title"))
            description = clean_html(item.findtext("description"))
            link = normalize_url(item.findtext("link"))
            if not title or not link:
                continue

            if not description:
                description = title

            published_iso, published_at = parse_pub_date(item.findtext("pubDate"))
            image_url = extract_image_url(item)

            articles.append(
                {
                    "title": title,
                    "description": description,
                    "content": description,
                    "category": category,
                    "image_url": image_url,
                    "source": source_name,
                    "url": link,
                    "published_at": published_at,
                    "published_iso": published_iso,
                }
            )
    return articles


def refresh_all_news():
    """Fetch latest news across all categories in parallel and store in SQLite."""
    fetched = []
    errors = []

    with ThreadPoolExecutor(max_workers=len(CATEGORIES)) as pool:
        future_map = {pool.submit(fetch_rss_category, cat): cat for cat in CATEGORIES}
        for future in as_completed(future_map):
            cat = future_map[future]
            try:
                fetched.extend(future.result())
            except Exception as exc:
                errors.append(f"{cat}: {exc}")

    if not fetched:
        raise RuntimeError("Unable to reach news feeds. Please check your internet connection.")

    conn = get_db_connection()
    cursor = conn.cursor()

    # Remove old placeholder sample rows (those without a real article URL)
    cursor.execute(
        """
        DELETE FROM articles
        WHERE (url IS NULL OR url = '')
          AND id NOT IN (SELECT article_id FROM saved_articles)
        """
    )

    inserted = 0
    for art in fetched:
        cursor.execute(
            """
            INSERT OR IGNORE INTO articles
                (title, description, content, category, image_url, source, url, published_at, published_iso)
            VALUES
                (:title, :description, :content, :category, :image_url, :source, :url, :published_at, :published_iso)
            """,
            art,
        )
        if cursor.rowcount > 0:
            inserted += 1

    conn.commit()
    conn.close()
    return {"fetched": len(fetched), "inserted": inserted, "warnings": errors}


@app.route("/")
def index():
    """Render the main Personalized News Aggregator page."""
    return render_template("index.html", categories=CATEGORIES)


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    """Fetch the latest live news articles and update SQLite."""
    try:
        stats = refresh_all_news()
        return jsonify({"status": "ok", **stats})
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 502


@app.route("/api/articles", methods=["GET"])
def get_articles():
    """Return filtered news articles sorted by newest published date."""
    category = request.args.get("category", "All").strip()
    search = request.args.get("search", "").strip()
    personalized = request.args.get("personalized", "false").lower() == "true"
    saved_only = request.args.get("saved", "false").lower() == "true"

    conn = get_db_connection()

    query = """
        SELECT
            a.*,
            CASE WHEN s.article_id IS NOT NULL THEN 1 ELSE 0 END AS is_saved
        FROM articles a
        LEFT JOIN saved_articles s ON a.id = s.article_id
        WHERE 1=1
    """
    params = []

    if saved_only:
        query += " AND s.article_id IS NOT NULL"

    if personalized:
        interest_rows = conn.execute("SELECT category FROM interests").fetchall()
        selected_categories = [row["category"] for row in interest_rows]
        if not selected_categories:
            conn.close()
            return jsonify({"articles": [], "needs_interests": True})
        placeholders = ",".join("?" for _ in selected_categories)
        query += f" AND a.category IN ({placeholders})"
        params.extend(selected_categories)

    if category and category != "All":
        query += " AND a.category = ?"
        params.append(category)

    if search:
        like_term = f"%{search}%"
        query += " AND (a.title LIKE ? OR a.description LIKE ? OR a.source LIKE ? OR a.category LIKE ?)"
        params.extend([like_term, like_term, like_term, like_term])

    query += " ORDER BY a.published_iso DESC, a.id DESC"

    rows = conn.execute(query, params).fetchall()
    conn.close()

    articles = []
    for row in rows:
        item = dict(row)
        item["is_saved"] = bool(item["is_saved"])
        articles.append(item)

    return jsonify({"articles": articles, "needs_interests": False})


def fetch_full_article_text(url):
    """Best-effort extraction of full article paragraphs from the source webpage."""
    if not url:
        return ""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")

        article_match = re.search(
            r"<article\b[^>]*>(.*?)</article>", page_html, re.DOTALL | re.IGNORECASE
        )
        chunk = article_match.group(1) if article_match else page_html
        raw_paras = re.findall(r"<p\b[^>]*>(.*?)</p>", chunk, re.DOTALL | re.IGNORECASE)

        paragraphs = []
        seen = set()
        for raw_p in raw_paras:
            text = clean_html(raw_p)
            if len(text) > 35 and text not in seen:
                seen.add(text)
                paragraphs.append(text)
            if len(paragraphs) >= 25:
                break

        return "\n\n".join(paragraphs)
    except Exception:
        return ""


@app.route("/api/articles/<int:article_id>", methods=["GET"])
def get_article_detail(article_id):
    """Return full details for a single article, fetching full text if needed."""
    conn = get_db_connection()
    row = conn.execute(
        """
        SELECT
            a.*,
            CASE WHEN s.article_id IS NOT NULL THEN 1 ELSE 0 END AS is_saved
        FROM articles a
        LEFT JOIN saved_articles s ON a.id = s.article_id
        WHERE a.id = ?
        """,
        (article_id,),
    ).fetchone()

    if row is None:
        conn.close()
        return jsonify({"error": "Article not found"}), 404

    article = dict(row)
    article["is_saved"] = bool(article["is_saved"])

    content = (article.get("content") or "").strip()
    description = (article.get("description") or "").strip()

    # Fetch and cache full article text if we only have the RSS summary
    if article.get("url") and (not content or content == description):
        extracted = fetch_full_article_text(article["url"])
        if extracted and len(extracted) > len(description) + 40:
            content = extracted
            article["content"] = content
            conn.execute(
                "UPDATE articles SET content = ? WHERE id = ?",
                (content, article_id),
            )
            conn.commit()

    conn.close()

    has_full = bool(content and content != description and len(content) > len(description) + 20)
    article["full_content_available"] = has_full
    if not content:
        article["content"] = description

    return jsonify(article)


@app.route("/api/interests", methods=["GET"])
def get_interests():
    """Return the user's selected favourite categories."""
    conn = get_db_connection()
    rows = conn.execute("SELECT category FROM interests ORDER BY id ASC").fetchall()
    conn.close()
    return jsonify({"interests": [row["category"] for row in rows]})


@app.route("/api/interests", methods=["POST"])
def update_interests():
    """Save the user's selected favourite categories."""
    data = request.get_json(silent=True) or {}
    selected = data.get("categories", [])

    valid_selected = [cat for cat in selected if cat in CATEGORIES]

    conn = get_db_connection()
    conn.execute("DELETE FROM interests")
    for cat in valid_selected:
        conn.execute("INSERT OR IGNORE INTO interests (category) VALUES (?)", (cat,))
    conn.commit()
    conn.close()

    return jsonify({"interests": valid_selected, "message": "Interests updated successfully."})


@app.route("/api/saved/<int:article_id>", methods=["POST"])
def save_article(article_id):
    """Bookmark/save an article."""
    conn = get_db_connection()
    exists = conn.execute("SELECT id FROM articles WHERE id = ?", (article_id,)).fetchone()
    if exists is None:
        conn.close()
        return jsonify({"error": "Article not found"}), 404

    conn.execute("INSERT OR IGNORE INTO saved_articles (article_id) VALUES (?)", (article_id,))
    conn.commit()
    conn.close()
    return jsonify({"saved": True, "article_id": article_id})


@app.route("/api/saved/<int:article_id>", methods=["DELETE"])
def unsave_article(article_id):
    """Remove an article from saved news."""
    conn = get_db_connection()
    conn.execute("DELETE FROM saved_articles WHERE article_id = ?", (article_id,))
    conn.commit()
    conn.close()
    return jsonify({"saved": False, "article_id": article_id})


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
