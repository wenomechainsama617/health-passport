-- ==========================================
-- UniVital 健康護照 PostgreSQL 資料庫結構與測試資料
-- ==========================================

-- 1. 使用者基本資料表
CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    gender VARCHAR(10) DEFAULT 'unknown',
    birth_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. 健康存摺與就醫紀錄表
CREATE TABLE IF NOT EXISTS health_records (
    record_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    record_date DATE NOT NULL,
    hospital_name VARCHAR(100),
    department VARCHAR(50),
    medical_note TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. 健身與體態管理紀錄表
CREATE TABLE IF NOT EXISTS fitness_records (
    fitness_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    record_date DATE NOT NULL,
    weight DECIMAL(5, 2),
    body_fat DECIMAL(4, 1),
    exercise_type VARCHAR(50),
    duration_minutes INT,
    calories_burned INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. 睡眠與熬夜作息監測表
CREATE TABLE IF NOT EXISTS sleep_records (
    sleep_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    sleep_time TIMESTAMP,
    wake_time DATE NOT NULL,
    sleep_duration_hours DECIMAL(4, 1),
    sleep_quality INT CHECK (sleep_quality BETWEEN 1 AND 5),
    is_stayed_up_late BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. 久坐提醒紀錄表
CREATE TABLE IF NOT EXISTS sedentary_logs (
    log_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    alert_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    sedentary_minutes INT NOT NULL,
    is_resolved BOOLEAN DEFAULT FALSE
);

-- 6. FHIR R4 病歷匯出歷史紀錄表
CREATE TABLE IF NOT EXISTS fhir_export_logs (
    export_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    fhir_bundle_id VARCHAR(100) NOT NULL,
    verify_url TEXT NOT NULL,
    exported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ==========================================
-- 寫入初始測試資料 (user_id = 1)
-- ==========================================

INSERT INTO users (username, email, gender, birth_date)
VALUES ('秦孝融', 'xiaorong@univital.health', 'male', '2006-01-12')
ON CONFLICT (email) DO NOTHING;

INSERT INTO health_records (user_id, record_date, hospital_name, department, medical_note)
VALUES 
    (1, '2026-11-20', '輔大附設醫院', '家醫科', '定期健康檢查與血液常規追蹤，數值正常'),
    (1, '2026-11-28', '輔大附設醫院', '復健科', '肩頸肌肉緊繃評估，建議規律伸展');

INSERT INTO fitness_records (user_id, record_date, weight, body_fat, exercise_type, duration_minutes, calories_burned)
VALUES 
    (1, '2026-11-27', 68.8, 16.4, '戶外慢跑 5km', 30, 320),
    (1, '2026-11-29', 68.5, 16.2, '重訓與核心訓練', 45, 380);

INSERT INTO sleep_records (user_id, sleep_time, wake_time, sleep_duration_hours, sleep_quality, is_stayed_up_late)
VALUES 
    (1, '2026-11-29 01:30:00', '2026-11-29', 6.5, 3, TRUE),
    (1, '2026-11-30 00:15:00', '2026-11-30', 7.5, 4, FALSE);