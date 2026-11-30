from flask import Flask, jsonify, request
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
from fhir_mapper import UniVitalFHIRMapper

app = Flask(__name__)
CORS(app)

DB_CONFIG = {
    "host": "localhost",
    "port": "5432",
    "database": "univital_db",
    "user": "postgres",
    "password": "your_password"
}

def get_fallback_data(user_id: int):
    """當本機尚未啟動 PostgreSQL 時，提供標準演示資料確保前端與 FHIR 流程暢通"""
    return (
        {
            "user_id": user_id,
            "name": "秦孝融",
            "gender": "male",
            "birth_date": "2006-01-12",
        },
        [
            {"visit_date": "2026-11-28", "diagnosis": "一般門診追蹤與健康檢查"},
        ],
        [
            {
                "record_date": "2026-11-29",
                "weight_kg": 68.5,
                "body_fat_pct": 16.2,
                "duration_minutes": 45,
                "calories_burned": 380,
            }
        ],
        [
            {
                "record_date": "2026-11-30",
                "sleep_minutes": 390,
                "overtime_minutes": 90,
                "sleep_debt_minutes": 90,
                "stay_up_reasons": ["趕專題報告"],
                "note": "睡眠品質評分：3/5",
            }
        ],
    )

@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok", "message": "UniVital 後端服務運作中"})

@app.route("/api/export-fhir", methods=["POST"])
def export_fhir():
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id", 1)
    data_source = "PostgreSQL"

    try:
        conn = psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)
        cur = conn.cursor()

        cur.execute("SELECT * FROM users WHERE user_id = %s;", (user_id,))
        user_row = cur.fetchone()
        if not user_row:
            raise ValueError("資料庫尚無該使用者資料，切換至演示資料")

        user_data = {
            "user_id": user_row["user_id"],
            "name": user_row["username"],
            "gender": user_row.get("gender", "unknown"),
            "birth_date": str(user_row.get("birth_date", "2000-01-01")),
        }

        cur.execute("SELECT * FROM health_records WHERE user_id = %s;", (user_id,))
        outpatient_records = [
            {"visit_date": str(r["record_date"]), "diagnosis": r.get("medical_note") or "一般門診紀錄"}
            for r in cur.fetchall()
        ]

        cur.execute("SELECT * FROM fitness_records WHERE user_id = %s;", (user_id,))
        fitness_records = [
            {
                "record_date": str(r["record_date"]),
                "weight_kg": float(r["weight"]) if r.get("weight") else None,
                "body_fat_pct": float(r["body_fat"]) if r.get("body_fat") else None,
                "duration_minutes": r.get("duration_minutes"),
                "calories_burned": r.get("calories_burned"),
            }
            for r in cur.fetchall()
        ]

        cur.execute("SELECT * FROM sleep_records WHERE user_id = %s;", (user_id,))
        sleep_records = [
            {
                "record_date": str(r["wake_time"]),
                "sleep_minutes": float(r["sleep_duration_hours"] or 0) * 60,
                "overtime_minutes": 60 if r.get("is_stayed_up_late") else 0,
                "sleep_debt_minutes": max(0, 480 - float(r["sleep_duration_hours"] or 0) * 60),
                "stay_up_reasons": ["作息異常"] if r.get("is_stayed_up_late") else [],
                "note": f"睡眠品質評分：{r.get('sleep_quality', '-')}/5",
            }
            for r in cur.fetchall()
        ]

        cur.close()
        conn.close()
    except Exception:
        data_source = "Fallback Demo Data"
        user_data, outpatient_records, fitness_records, sleep_records = get_fallback_data(user_id)

    try:
        mapper = UniVitalFHIRMapper(fhir_base_url="http://hapi.fhir.org/baseR4")
        bundle = mapper.build_health_passport_bundle(
            user_data=user_data,
            outpatient_records=outpatient_records,
            fitness_records=fitness_records,
            sleep_records=sleep_records,
        )
        res = mapper.send_bundle(bundle)

        if res.status_code in (200, 201):
            bundle_id = res.json().get("id")
            return jsonify({
                "status": "success",
                "data_source": data_source,
                "fhir_bundle_id": bundle_id,
                "verify_url": f"http://hapi.fhir.org/baseR4/Bundle/{bundle_id}",
            })
        return jsonify({"status": "error", "detail": res.text}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000, debug=True)