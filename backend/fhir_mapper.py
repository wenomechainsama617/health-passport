import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
import requests


class UniVitalFHIRMapper:
    """
    UniVital 健康護照 - PostgreSQL 轉 HL7 FHIR R4 資料映射與傳送器
    """

    def __init__(self, fhir_base_url: str = "http://hapi.fhir.org/baseR4"):
        self.fhir_base_url = fhir_base_url.rstrip("/")

    # =========================================================================
    # 1. 【病患基本資料】 ➔ Patient Resource
    # =========================================================================
    def map_patient(self, user_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        將 users 資料表轉換為 FHIR R4 Patient Resource
        """
        patient_uuid = str(uuid.uuid4())
        gender_map = {
            "M": "male",
            "male": "male",
            "男": "male",
            "F": "female",
            "female": "female",
            "女": "female",
        }
        raw_gender = str(user_data.get("gender", "unknown"))
        fhir_gender = gender_map.get(raw_gender, "unknown")

        patient_resource = {
            "resourceType": "Patient",
            "id": patient_uuid,
            "identifier": [
                {
                    "use": "official",
                    "system": "https://univital.health/patient-id",
                    "value": str(user_data.get("identifier") or user_data.get("user_id")),
                }
            ],
            "name": [
                {
                    "use": "official",
                    "text": user_data.get("name", "未命名使用者"),
                }
            ],
            "gender": fhir_gender,
            "birthDate": str(user_data.get("birth_date")),  # 格式需為 YYYY-MM-DD
        }
        return patient_resource

    # =========================================================================
    # 2. 【健康存摺模組】 ➔ Encounter / MedicationStatement / Procedure
    # =========================================================================
    def map_outpatient_encounter(
        self, record: Dict[str, Any], patient_ref: str
    ) -> Dict[str, Any]:
        """
        門診就醫紀錄 ➔ Encounter (class.code = "AMB")
        """
        visit_date = str(record.get("visit_date"))  # YYYY-MM-DD 或 ISO8601
        return {
            "resourceType": "Encounter",
            "id": str(uuid.uuid4()),
            "status": "finished",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "AMB",
                "display": "ambulatory",
            },
            "subject": {"reference": patient_ref},
            "period": {
                "start": visit_date,
                "end": visit_date,
            },
            "reasonCode": [
                {
                    "text": record.get("diagnosis", "一般門診就醫"),
                }
            ],
        }

    def map_inpatient_encounter(
        self, record: Dict[str, Any], patient_ref: str
    ) -> Dict[str, Any]:
        """
        住院紀錄 ➔ Encounter (class.code = "IMP")
        """
        period: Dict[str, str] = {"start": str(record.get("admission_date"))}
        if record.get("discharge_date"):
            period["end"] = str(record.get("discharge_date"))

        return {
            "resourceType": "Encounter",
            "id": str(uuid.uuid4()),
            "status": "finished" if record.get("discharge_date") else "in-progress",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "IMP",
                "display": "inpatient encounter",
            },
            "subject": {"reference": patient_ref},
            "period": period,
            "reasonCode": [
                {
                    "text": record.get("admission_reason", "住院治療"),
                }
            ],
        }

    def map_medication_statement(
        self, record: Dict[str, Any], patient_ref: str
    ) -> Dict[str, Any]:
        """
        用藥紀錄 ➔ MedicationStatement
        """
        dosage_text = record.get("dosage_instruction", "")
        days = record.get("days")
        if days:
            dosage_text = f"{dosage_text}（共 {days} 天）".strip()

        med_resource: Dict[str, Any] = {
            "resourceType": "MedicationStatement",
            "id": str(uuid.uuid4()),
            "status": "active",
            "medicationCodeableConcept": {
                "text": record.get("medication_name", "未標示藥品"),
            },
            "subject": {"reference": patient_ref},
            "dosage": [
                {
                    "text": dosage_text or "依醫囑服用",
                }
            ],
        }

        if days:
            med_resource["dosage"][0]["timing"] = {
                "repeat": {
                    "boundsDuration": {
                        "value": float(days),
                        "unit": "days",
                        "system": "http://unitsofmeasure.org",
                        "code": "d",
                    }
                }
            }

        if record.get("start_date"):
            med_resource["effectivePeriod"] = {"start": str(record["start_date"])}

        return med_resource

    def map_procedure(
        self, record: Dict[str, Any], patient_ref: str
    ) -> Dict[str, Any]:
        """
        手術紀錄 ➔ Procedure (status = "completed")
        """
        return {
            "resourceType": "Procedure",
            "id": str(uuid.uuid4()),
            "status": "completed",
            "code": {
                "text": record.get("procedure_name", "未命名手術處置"),
            },
            "subject": {"reference": patient_ref},
            "performedDateTime": str(record.get("performed_date")),
        }

    # =========================================================================
    # 3. 【健身與體態管理模組】 ➔ Observation (LOINC 編碼)
    # =========================================================================
    def _create_quantity_observation(
        self,
        patient_ref: str,
        loinc_code: str,
        loinc_display: str,
        value: float,
        unit: str,
        ucum_code: str,
        effective_dt: str,
        category_code: str = "vital-signs",
    ) -> Dict[str, Any]:
        """建立單一數值型 Observation 的通用輔助函式"""
        return {
            "resourceType": "Observation",
            "id": str(uuid.uuid4()),
            "status": "final",
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                            "code": category_code,
                        }
                    ]
                }
            ],
            "code": {
                "coding": [
                    {
                        "system": "http://loinc.org",
                        "code": loinc_code,
                        "display": loinc_display,
                    }
                ],
                "text": loinc_display,
            },
            "subject": {"reference": patient_ref},
            "effectiveDateTime": effective_dt,
            "valueQuantity": {
                "value": round(float(value), 2),
                "unit": unit,
                "system": "http://unitsofmeasure.org",
                "code": ucum_code,
            },
        }

    def map_fitness_observations(
        self, record: Dict[str, Any], patient_ref: str
    ) -> List[Dict[str, Any]]:
        """
        將單筆健身與體態管理紀錄拆解為多個標準 LOINC Observation Resources
        """
        observations: List[Dict[str, Any]] = []
        effective_dt = str(
            record.get("record_date") or datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        )

        # 定義欄位與 LOINC / UCUM 單位對應表
        metrics_spec = [
            ("height_cm", "8302-2", "Body height", "cm", "cm", "vital-signs"),
            ("weight_kg", "29463-7", "Body weight", "kg", "kg", "vital-signs"),
            ("bmi", "39156-5", "Body mass index (BMI)", "kg/m2", "kg/m2", "vital-signs"),
            ("body_fat_pct", "41982-0", "Body fat [Mass/Mass] in Body", "%", "%", "vital-signs"),
            ("duration_minutes", "55411-3", "Exercise duration", "min", "min", "activity"),
            ("calories_burned", "41981-2", "Calories burned", "kcal", "kcal", "activity"),
        ]

        for field, code, display, unit, ucum, category in metrics_spec:
            val = record.get(field)
            if val is not None:
                observations.append(
                    self._create_quantity_observation(
                        patient_ref=patient_ref,
                        loinc_code=code,
                        loinc_display=display,
                        value=val,
                        unit=unit,
                        ucum_code=ucum,
                        effective_dt=effective_dt,
                        category_code=category,
                    )
                )

        return observations

    # =========================================================================
    # 4. 【熬夜與作息檢測模組】 ➔ Observation (LOINC 93832-4 + component + note)
    # =========================================================================
    def map_sleep_observation(
        self, record: Dict[str, Any], patient_ref: str
    ) -> Dict[str, Any]:
        """
        熬夜與作息檢測紀錄 ➔ Observation (LOINC 93832-4)
        - valueQuantity: 實際睡眠分鐘數 (min)
        - component: overtimeMinutes 與 sleepDebtMinutes
        - note: 熬夜原因陣列與文字備註
        """
        effective_dt = str(
            record.get("record_date") or datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        sleep_minutes = float(record.get("sleep_minutes", 0))
        overtime_minutes = float(record.get("overtime_minutes", 0))
        sleep_debt_minutes = float(record.get("sleep_debt_minutes", 0))

        # 組合熬夜原因陣列與備註文字給醫師判讀
        reasons: List[str] = record.get("stay_up_reasons") or []
        user_memo: str = record.get("note", "").strip()

        note_parts = []
        if reasons:
            note_parts.append(f"熬夜主訴原因：{'、'.join(reasons)}")
        if user_memo:
            note_parts.append(f"使用者備註：{user_memo}")
        combined_note = "；".join(note_parts) if note_parts else "無特殊作息異常主訴"

        observation: Dict[str, Any] = {
            "resourceType": "Observation",
            "id": str(uuid.uuid4()),
            "status": "final",
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                            "code": "activity",
                        }
                    ]
                }
            ],
            "code": {
                "coding": [
                    {
                        "system": "http://loinc.org",
                        "code": "93832-4",
                        "display": "Sleep duration",
                    }
                ],
                "text": "睡眠持續時間與作息檢測",
            },
            "subject": {"reference": patient_ref},
            "effectiveDateTime": effective_dt,
            "valueQuantity": {
                "value": sleep_minutes,
                "unit": "min",
                "system": "http://unitsofmeasure.org",
                "code": "min",
            },
            "component": [
                {
                    "code": {
                        "coding": [
                            {
                                "system": "https://univital.health/CodeSystem/sleep-metrics",
                                "code": "overtimeMinutes",
                                "display": "熬夜超時分鐘數",
                            }
                        ],
                        "text": "overtimeMinutes",
                    },
                    "valueQuantity": {
                        "value": overtime_minutes,
                        "unit": "min",
                        "system": "http://unitsofmeasure.org",
                        "code": "min",
                    },
                },
                {
                    "code": {
                        "coding": [
                            {
                                "system": "https://univital.health/CodeSystem/sleep-metrics",
                                "code": "sleepDebtMinutes",
                                "display": "睡眠負債分鐘數",
                            }
                        ],
                        "text": "sleepDebtMinutes",
                    },
                    "valueQuantity": {
                        "value": sleep_debt_minutes,
                        "unit": "min",
                        "system": "http://unitsofmeasure.org",
                        "code": "min",
                    },
                },
            ],
            "note": [
                {
                    "text": combined_note,
                }
            ],
        }
        return observation

    # =========================================================================
    # 5. 組裝成 FHIR R4 Bundle (type = "collection")
    # =========================================================================
    def build_health_passport_bundle(
        self,
        user_data: Dict[str, Any],
        outpatient_records: Optional[List[Dict[str, Any]]] = None,
        inpatient_records: Optional[List[Dict[str, Any]]] = None,
        medication_records: Optional[List[Dict[str, Any]]] = None,
        procedure_records: Optional[List[Dict[str, Any]]] = None,
        fitness_records: Optional[List[Dict[str, Any]]] = None,
        sleep_records: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        將個人所有健康數據打包成 FHIR R4 Bundle (type: "collection")
        """
        entries: List[Dict[str, Any]] = []

        # 1. 建立 Patient 並取得內部 urn:uuid 參照
        patient_res = self.map_patient(user_data)
        patient_full_url = f"urn:uuid:{patient_res['id']}"
        entries.append(
            {
                "fullUrl": patient_full_url,
                "resource": patient_res,
            }
        )

        # 2. 健康存摺：門診、住院、用藥、手術
        for rec in outpatient_records or []:
            res = self.map_outpatient_encounter(rec, patient_full_url)
            entries.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res})

        for rec in inpatient_records or []:
            res = self.map_inpatient_encounter(rec, patient_full_url)
            entries.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res})

        for rec in medication_records or []:
            res = self.map_medication_statement(rec, patient_full_url)
            entries.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res})

        for rec in procedure_records or []:
            res = self.map_procedure(rec, patient_full_url)
            entries.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res})

        # 3. 健身與體態管理：身高、體重、BMI、體脂、運動時間、熱量
        for rec in fitness_records or []:
            obs_list = self.map_fitness_observations(rec, patient_full_url)
            for obs in obs_list:
                entries.append({"fullUrl": f"urn:uuid:{obs['id']}", "resource": obs})

        # 4. 熬夜與作息檢測：睡眠時間 + component + note
        for rec in sleep_records or []:
            obs = self.map_sleep_observation(rec, patient_full_url)
            entries.append({"fullUrl": f"urn:uuid:{obs['id']}", "resource": obs})

        bundle = {
            "resourceType": "Bundle",
            "id": str(uuid.uuid4()),
            "type": "collection",
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "entry": entries,
        }
        return bundle

    # =========================================================================
    # 6. 傳送 Bundle 至 FHIR 伺服器
    # =========================================================================
    def send_bundle(self, bundle: Dict[str, Any]) -> requests.Response:
        """
        將打包好的 FHIR Bundle POST 至 FHIR Server 的 /Bundle 端點
        """
        endpoint = f"{self.fhir_base_url}/Bundle"
        headers = {
            "Content-Type": "application/fhir+json; charset=utf-8",
            "Accept": "application/fhir+json",
        }
        response = requests.post(
            endpoint,
            headers=headers,
            data=json.dumps(bundle, ensure_ascii=False).encode("utf-8"),
            timeout=20,
        )
        return response


# =============================================================================
# 測試與驗證程式 (模擬從 PostgreSQL 撈出資料並發送至 HAPI FHIR 測試伺服器)
# =============================================================================
if __name__ == "__main__":
    # 模擬 PostgreSQL 查詢結果 (實際開發時可替換為 psycopg2 RealDictCursor 回傳的 dict)
    mock_user = {
        "user_id": 1001,
        "identifier": "A123456789",
        "name": "王小明",
        "gender": "male",
        "birth_date": "2003-05-18",
    }

    mock_outpatient = [
        {
            "visit_date": "2026-11-10",
            "diagnosis": "急性上呼吸道感染（感冒）",
        }
    ]

    mock_inpatient = [
        {
            "admission_date": "2025-08-01",
            "discharge_date": "2025-08-04",
            "admission_reason": "急性闌尾炎住院觀察與術後照護",
        }
    ]

    mock_medications = [
        {
            "medication_name": "普拿疼加強錠 (Acetaminophen 500mg)",
            "dosage_instruction": "三餐飯後每次 1 顆",
            "days": 3,
            "start_date": "2026-11-10",
        }
    ]

    mock_procedures = [
        {
            "procedure_name": "腹腔鏡闌尾切除術 (Laparoscopic Appendectomy)",
            "performed_date": "2025-08-02T14:30:00+08:00",
        }
    ]

    mock_fitness = [
        {
            "record_date": "2026-11-29T18:00:00+08:00",
            "height_cm": 175.0,
            "weight_kg": 68.5,
            "bmi": 22.37,
            "body_fat_pct": 16.5,
            "duration_minutes": 45,
            "calories_burned": 380,
        }
    ]

    mock_sleep = [
        {
            "record_date": "2026-11-30T08:00:00+08:00",
            "sleep_minutes": 310,        # 實際睡了 5 小時 10 分
            "overtime_minutes": 110,     # 超過目標就寢時間 110 分鐘
            "sleep_debt_minutes": 170,   # 累積睡眠負債 170 分鐘
            "stay_up_reasons": ["趕專題報告", "喝咖啡"],
            "note": "凌晨 2:30 才入睡，早上 7:40 起床精神略差",
        }
    ]

    # 1. 初始化轉換器並建立 FHIR R4 Bundle
    mapper = UniVitalFHIRMapper(fhir_base_url="http://hapi.fhir.org/baseR4")
    fhir_bundle = mapper.build_health_passport_bundle(
        user_data=mock_user,
        outpatient_records=mock_outpatient,
        inpatient_records=mock_inpatient,
        medication_records=mock_medications,
        procedure_records=mock_procedures,
        fitness_records=mock_fitness,
        sleep_records=mock_sleep,
    )

    print("=== 產生的 FHIR R4 Bundle JSON 預覽 ===")
    print(json.dumps(fhir_bundle, indent=2, ensure_ascii=False))

    # 2. 發送 POST 請求至 HAPI FHIR 測試伺服器並驗證狀態碼
    print("\n正在傳送 Bundle 至 HAPI FHIR 測試伺服器...")
    try:
        res = mapper.send_bundle(fhir_bundle)
        print(f"HTTP 回傳狀態碼: {res.status_code}")

        if res.status_code in (200, 201):
            resp_json = res.json()
            print("✅ 傳送成功！伺服器已接收並驗證 FHIR Bundle。")
            print(f"伺服器配發的 Bundle ID: {resp_json.get('id')}")
            print(f"驗證查詢網址: http://hapi.fhir.org/baseR4/Bundle/{resp_json.get('id')}")
        else:
            print("❌ 傳送失敗，伺服器回傳錯誤細節：")
            print(res.text)
    except requests.RequestException as e:
        print(f"❌ 網路連線異常：{e}")