import sqlite3
import json
import re
import os
import sympy as sp
from openai import OpenAI
from dotenv import load_dotenv

# 1. Загружаем переменные из файла .env
load_dotenv()

# 2. Получаем ключ и делаем безопасную проверку
API_KEY = os.getenv('DASHSCOPE_API_KEY')

if not API_KEY or API_KEY == 'твой_ключ_тут':
    print(" ОШИБКА: API-ключ не найден!")
    print("Проверь, что файл .env создан в папке проекта и содержит строку DASHSCOPE_API_KEY=sk-...")
    exit(1)

# Показываем замаскированный ключ для спокойствия (например: sk-abc...xyz)
masked_key = f"{API_KEY[:6]}****{API_KEY[-4:]}" if len(API_KEY) > 10 else "****"
print(f" API-ключ успешно загружен: {masked_key}")

# 3. Инициализируем клиент OpenAI (совместимый с DashScope)
client = OpenAI(
    api_key=API_KEY,
    base_url="https://dashscope-intl.aliyuncs.com/compatible-mode/v1" 
)

# Промпт учителя
TEACHER_PROMPT = """Ты математик-исследователь в вакууме. 
Получаешь абстрактное условие задачи (дифференциальное уравнение).

ТВОИ ПРАВИЛА:
1. Не ищи готовые решения в интернете.
2. Работай с абстрактными символами.
3. Опиши метод решения пошагово в chain_of_thought.
4. НЕ пытайся угадать финальную формулу в уме. В поле solution_formula напиши либо точную формулу, если ты в ней на 100% уверен, либо напиши "Решение будет найдено символьно через sp.dsolve".
5. В verification_code ты ОБЯЗАН использовать sp.dsolve для нахождения решения, а затем подставить его в исходное уравнение для строгой проверки.
6. ВАЖНО: В конце verification_code ОБЯЗАТЕЛЬНО присвой результат проверки в переменную result. Например: result = sp.simplify(check_equation) == 0. НЕ используй print() вместо присваивания.

ФОРМАТ ОТВЕТА (строго JSON, без markdown):
{{
    "chain_of_thought": "пошаговое рассуждение о методе",
    "solution_formula": "финальная формула или указание на dsolve",
    "verification_code": "Python-код, который заканчивается строкой result = ..."
}}

УСЛОВИЕ ЗАДАЧИ:
{task}
"""

import re  # добавь в начало файла

def call_qwen(task_text):
    """Вызов Qwen с максимальным логированием для диагностики"""
    try:
        
        response = client.chat.completions.create(
            model='qwen-max',
            messages=[
                {'role': 'system', 'content': 'Отвечай ИСКЛЮЧИТЕЛЬНО валидным JSON. Никакого текста до или после. Никаких markdown.'},
                {'role': 'user', 'content': TEACHER_PROMPT.format(task=task_text)}
            ],
            temperature=0.3
        )
        
        content = response.choices[0].message.content
        
        # === ДЕТАЛЬНОЕ ЛОГИРОВАНИЕ ===
        print("\n" + "=" * 60)
        print("[DEBUG] СЫРОЙ ОТВЕТ МОДЕЛИ:")
        print("-" * 60)
        print(content)
        print("-" * 60)
        print(f"[DEBUG] Тип: {type(content).__name__}, длина: {len(content)}")
        print(f"[DEBUG] Первые 100 символов (repr): {repr(content[:100])}")
        print(f"[DEBUG] Последние 100 символов (repr): {repr(content[-100:])}")
        print("=" * 60 + "\n")
        
        # === ПОПЫТКА ПРЯМОГО ПАРСИНГА ===
        try:
            result = json.loads(content)
            print(f"[DEBUG] Прямой парсинг успешен, ключи: {list(result.keys())}")
            return result
        except json.JSONDecodeError as e:
            print(f"[DEBUG] Прямой парсинг не удался: {e}")
        
        # === ПОПЫТКА 2: Извлечение JSON из markdown ===
        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if json_match:
            try:
                result = json.loads(json_match.group(1))
                print(f"[DEBUG] Извлечение из markdown успешно, ключи: {list(result.keys())}")
                return result
            except json.JSONDecodeError as e:
                print(f"[DEBUG] Извлечение из markdown не удалось: {e}")
        
        # === ПОПЫТКА 3: Поиск последнего JSON-блока ===
        json_blocks = re.findall(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', content, re.DOTALL)
        print(f"[DEBUG] Найдено JSON-блоков: {len(json_blocks)}")
        if json_blocks:
            best = max(json_blocks, key=len)
            print(f"[DEBUG] Лучший блок (первые 100 символов): {repr(best[:100])}")
            try:
                result = json.loads(best)
                print(f"[DEBUG] Парсинг лучшего блока успешен, ключи: {list(result.keys())}")
                return result
            except json.JSONDecodeError as e:
                print(f"[DEBUG] Парсинг лучшего блока не удался: {e}")
        
        print("[DEBUG] Все попытки парсинга провалены")
        return None
        
    except Exception as e:
        print(f"[DEBUG] Критическая ошибка: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return None

import io
import sys

def verify_solution(verification_code):
    """Проверка решения через SymPy с перехватом stdout"""
    try:
        local_vars = {'sp': sp}
        
        # Перехватываем stdout
        old_stdout = sys.stdout
        sys.stdout = io.StringIO()
        
        try:
            exec(verification_code, {}, local_vars)
            stdout_output = sys.stdout.getvalue().strip()
        finally:
            sys.stdout = old_stdout
        
        # Если модель использовала result = ..., вернём его
        if 'result' in local_vars:
            return local_vars['result']
        
        # Если модель использовала print(...), попробуем распарсить вывод
        if stdout_output:
            print(f"[DEBUG] STDOUT от модели: {stdout_output}")
            
            # Проверяем, есть ли "True True" (оба условия выполнены)
            if 'True True' in stdout_output or stdout_output == 'True':
                return True
            
            # Проверяем, есть ли просто "True"
            if stdout_output == 'True':
                return True
            
            # Проверяем, равно ли вывод нулю
            if stdout_output == '0':
                return True
            
            # Если вывод числовой, вернём его (для отладки)
            try:
                return float(stdout_output)
            except ValueError:
                pass
        
        return None
    except Exception as e:
        print(f"Ошибка SymPy: {e}")
        return None

def save_to_db(raw_text, encrypted_text, solution_data, is_verified):
    """Сохранение в SQLite"""
    conn = sqlite3.connect('teacher_dataset.db')
    cursor = conn.cursor()
    
    # Сохраняем задачу
    cursor.execute('''
        INSERT INTO tasks (raw_text, encrypted_text, task_type)
        VALUES (?, ?, ?)
    ''', (raw_text, encrypted_text, 'ode_system'))
    task_id = cursor.lastrowid
    
    # Сохраняем решение
    cursor.execute('''
        INSERT INTO solutions 
        (task_id, chain_of_thought, solution_formula, verification_code, is_verified)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        task_id,
        solution_data['chain_of_thought'],
        solution_data['solution_formula'],
        solution_data['verification_code'],
        is_verified
    ))
    
    conn.commit()
    conn.close()
    print(f"Сохранено в БД (ID задачи: {task_id})")

def main():
    print("=" * 60)
    print("УЧИТЕЛЬ (нулевое приближение)")
    print("=" * 60)
    print("Введите задачу (или 'exit' для выхода):\n")
    
    while True:
        raw_task = input("\n ЗАДАЧА: ").strip()
        
        if raw_task.lower() == 'exit':
            break
        
        if not raw_task:
            continue
        
        print("\n Учитель думает...")
        solution = call_qwen(raw_task)
        
        if not solution:
            print(" Не удалось получить решение")
            continue
        
        try:
            print("\n РАССУЖДЕНИЕ:")
            print(solution['chain_of_thought'])
            
            print("\n РЕШЕНИЕ:")
            print(solution['solution_formula'])
        except KeyError as e:
            print(f"\n ОЖИДАЕМЫЕ КЛЮЧИ ОТСУТСТВУЮТ!")
            print(f"   Отсутствует ключ: {e}")
            print(f"   Доступные ключи: {list(solution.keys())}")
            print(f"   Полный ответ: {solution}")
            continue
        
        print("\n Проверяем через SymPy...")
        verification_result = verify_solution(solution['verification_code'])
        
        if verification_result is True or verification_result == 0:
            print(" ПРОВЕРКА ПРОЙДЕНА (символьно = 0)")
            is_verified = True
        else:
            print(f" ПРОВЕРКА ПРОВАЛЕНА (результат: {verification_result})")
            is_verified = False
        
        # Ручное подтверждение
        save_choice = input("\n Сохранить в датасет для обучения? (y/n): ").strip().lower()
        
        if save_choice == 'y':
            encrypted = input("\n Зашифрованное условие (или Enter чтобы пропустить): ").strip()
            save_to_db(raw_task, encrypted, solution, is_verified)
        
        print("\n" + "=" * 60)

if __name__ == '__main__':
    main()