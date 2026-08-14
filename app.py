from flask import Flask
import psycopg2
import redis
import os

app = Flask(__name__)

# Read environment variables (set in docker-compose.yml)
DB_HOST = os.getenv("DB_HOST", "db")
DB_NAME = os.getenv("DB_NAME", "visits")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
REDIS_HOST = os.getenv("REDIS_HOST", "redis")

def get_db_connection():
    """Establish a connection to PostgreSQL."""
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )

def init_db():
    """Create the visits table and initialize counter if not exists."""
    conn = get_db_connection()
    cur = conn.cursor()
    # Create table if it doesn't exist
    cur.execute("""
        CREATE TABLE IF NOT EXISTS visits (
            id SERIAL PRIMARY KEY,
            count INT NOT NULL
        );
    """)
    # Insert initial row with count=0 if table is empty
    cur.execute("INSERT INTO visits (count) SELECT 0 WHERE NOT EXISTS (SELECT 1 FROM visits);")
    conn.commit()
    cur.close()
    conn.close()

@app.route("/")
def index():
    """Main page: shows visit count."""
    # Try to get count from Redis cache
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)
    cached_count = r.get("visit_count")
    if cached_count is not None:
        return f"Total visits (from cache): {cached_count}"

    # If not cached, read from PostgreSQL
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT count FROM visits ORDER BY id DESC LIMIT 1;")
    row = cur.fetchone()
    count = row[0] if row else 0
    count += 1
    cur.execute("UPDATE visits SET count = %s WHERE id = (SELECT id FROM visits ORDER BY id DESC LIMIT 1);", (count,))
    conn.commit()
    cur.close()
    conn.close()

    # Store in Redis with expiry of 10 seconds
    r.setex("visit_count", 10, count)
    return f"Total visits: {count}"

if __name__ == "__main__":
    init_db()  # Initialize database on startup
    app.run(host="0.0.0.0", port=5000)
