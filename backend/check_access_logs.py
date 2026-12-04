import sqlite3

conn = sqlite3.connect("knowledge_assistant.db")
cursor = conn.cursor()

query = """
SELECT
    w.id,
    w.url,
    w.status,
    l.access_method,
    l.access_status,
    l.status_code,
    l.error_message
FROM websites w
LEFT JOIN website_access_logs l
    ON w.id = l.website_id
WHERE w.url LIKE '%httpbin.org/image/png%'
ORDER BY l.attempted_at DESC;
"""

cursor.execute(query)

for row in cursor.fetchall():
    print(row)

conn.close()