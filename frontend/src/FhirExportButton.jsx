import { useState } from "react";

export default function FhirExportButton({ userId = 1 }) {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  const handleExport = async () => {
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await fetch("http://localhost:3000/api/export-fhir", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: userId }),
      });
      const data = await response.json();

      if (response.ok && data.status === "success") {
        setResult(data);
      } else {
        setError(data.message || data.detail || "匯出失敗，請確認後端是否啟動");
      }
    } catch (err) {
      setError("無法連線至後端伺服器 (http://localhost:3000)");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ padding: "16px", border: "1px solid #e2e8f0", borderRadius: "12px", marginTop: "16px" }}>
      <h3 style={{ margin: "0 0 8px 0", fontSize: "16px" }}>HL7 FHIR R4 醫療資料交換</h3>
      <p style={{ margin: "0 0 12px 0", fontSize: "14px", color: "#64748b" }}>
        將健康存摺、體態與睡眠紀錄轉換為國際標準 FHIR R4 格式並上傳至模擬診所端。
      </p>

      <button
        onClick={handleExport}
        disabled={loading}
        style={{
          padding: "10px 18px",
          backgroundColor: loading ? "#94a3b8" : "#2563eb",
          color: "#ffffff",
          border: "none",
          borderRadius: "8px",
          cursor: loading ? "not-allowed" : "pointer",
          fontWeight: "600",
        }}
      >
        {loading ? "正在轉換並傳送至 HAPI FHIR..." : "一鍵匯出 FHIR R4 病歷"}
      </button>

      {error && (
        <p style={{ marginTop: "12px", color: "#dc2626", fontSize: "14px" }}>
          錯誤：{error}
        </p>
      )}

      {result && (
        <div style={{ marginTop: "12px", padding: "12px", backgroundColor: "#f0fdf4", borderRadius: "8px", fontSize: "14px" }}>
          <div style={{ color: "#15803d", fontWeight: "600" }}>
            傳送成功（資料來源：{result.data_source}）
          </div>
          <div style={{ marginTop: "4px" }}>Bundle ID：{result.fhir_bundle_id}</div>
          <a
            href={result.verify_url}
            target="_blank"
            rel="noreferrer"
            style={{ display: "inline-block", marginTop: "6px", color: "#2563eb", textDecoration: "underline" }}
          >
            點擊開啟 HAPI FHIR 伺服器驗證紀錄
          </a>
        </div>
      )}
    </div>
  );
}