import sqlite3

conn = sqlite3.connect('teacher_dataset.db')
cursor = conn.cursor()

cursor.execute('''
    SELECT t.id, t.raw_text, s.is_verified, s.solution_formula
    FROM tasks t
    JOIN solutions s ON t.id = s.task_id
    ORDER BY t.created_at DESC
    LIMIT 10
''')

print("Последние 10 попыток:")
print("-" * 80)
for row in cursor.fetchall():
    status = "\^_^/" if row[2] else "/о_0\\"
    print(f"[{status}] ID {row[0]}: {row[1][:50]}...")
    print(f"    Решение: {row[3][:80]}...\n")

conn.close()