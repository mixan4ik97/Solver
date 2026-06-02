import sqlite3

conn = sqlite3.connect('teacher_dataset.db')
cursor = conn.cursor()

# Таблица задач
cursor.execute('''
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_text TEXT NOT NULL,
    encrypted_text TEXT,
    task_type TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
''')

# Таблица попыток решения
cursor.execute('''
CREATE TABLE IF NOT EXISTS solutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER,
    chain_of_thought TEXT,
    solution_formula TEXT,
    verification_code TEXT,
    is_verified BOOLEAN,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES tasks (id)
)
''')

# Индексы для быстрого поиска
cursor.execute('CREATE INDEX IF NOT EXISTS idx_task_type ON tasks(task_type)')
cursor.execute('CREATE INDEX IF NOT EXISTS idx_verified ON solutions(is_verified)')

conn.commit()
conn.close()
print("База данных создана!")