

  let patients = [];
  try{
    const rawPatients = JSON.parse(document.getElementById("doctorPatientsSeed").textContent);
    if(Array.isArray(rawPatients)) patients = rawPatients;
  }catch(e){}

  const allNames = patients.map(p => p.name).filter(Boolean);

  // Live records JSON must be parsed before we try to merge it into the patient rows.
  // Otherwise the page throws "Cannot access 'liveRecordsRaw' before initialization" and no patient card renders.
  let liveRecordsRaw = {};
  try{
    liveRecordsRaw = JSON.parse(document.getElementById("liveRecords").textContent);
  }catch(e){}

  function toNum(value, fallback = 0){
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
  }

  const patientsMerged = applyLiveRecords(patients);

  async function fetchJsonWithTimeout(url, timeoutMs = 2500){
    try{
      const timer = new Promise((_, reject)=> setTimeout(()=> reject(new Error('timeout')), timeoutMs));
      const res = await Promise.race([fetch(url), timer]);
      return await res.json();
    }catch(_){
      return null;
    }
  }

  async function fetchBackendHistory(patient){
    const params = new URLSearchParams();
    if(patient && patient.username) params.set("patient_key", patient.username);
    else if(patient && patient.name) params.set("patient_name", patient.name);
    const data = await fetchJsonWithTimeout(`/api/backend/patient/history/${params.toString() ? `?${params.toString()}` : ''}`);
    if(!data || !data.ok || !Array.isArray(data.items)) return null;
    return data.items;
  }

  const listItems = patientsMerged.map((p, i) => ({
    id: p.id || ("P-" + String(500 + i).padStart(3,"0")),
    username: p.username || "",
    name: p.name || `Danışan ${i + 1}`,
    last: p.last || "—",
    risk: p.risk || "Stabil",
    badge: p.badge || "ok",
    mood: typeof p.mood === "number" ? p.mood : 0,
    stress: toNum(p.stress, 0),
    sleep: p.sleep || "—",
    themes: Array.isArray(p.themes) && p.themes.length ? p.themes : ["—"],
    note: p.note || "Henüz günlük kayıt yok.",
    self_report: p.self_report || null,
    latestRecord: p.latestRecord || {},
    latestAnalysis: p.latestAnalysis || {},
    weeklyRecords: Array.isArray(p.weeklyRecords) ? p.weeklyRecords : undefined,
    weeklyStress: Array.isArray(p.weeklyStress) ? p.weeklyStress : undefined,
  }));


  const patientList = document.getElementById("patientList");
  const patientDetail = document.getElementById("patientDetail");
  const patientSearch = document.getElementById("patientSearch");

  // Theme preference map coming from server (theme_prefs.json)
  let ptmData = {};
  try{
    ptmData = JSON.parse(document.getElementById("ptm").textContent);
  }catch(e){}
  window.__PATIENT_THEME_MAP__ = ptmData;

  function applyLiveRecords(baseRows){
    return baseRows.map(p => {
      const rec = liveRecordsRaw[p.name];
      if(!rec) return p;
      const weekly = Array.isArray(rec.weekly) ? rec.weekly : [];
      const backendLevel = rec.backend_risk_level || '';
      const derivedRisk = backendLevel ? riskLabelTr(backendLevel) : (rec.risk || p.risk);
      const derivedBadge = backendLevel ? riskBadgeFromLevel(backendLevel) : (rec.badge || p.badge);
      const recMoodScore = Number(rec.mood_score);
      const derivedMood = Number.isFinite(recMoodScore) ? recMoodScore : moodScoreFromLabel(rec.backend_emotion_label || '', p.mood);
      const recStress = Number(rec.stress);
      return {
        ...p,
        username: p.username || rec.patient_key || "",
        last: formatTimestampLabel(rec.timestamp) || p.last,
        risk: derivedRisk,
        badge: derivedBadge,
        mood: typeof derivedMood === "number" ? derivedMood : p.mood,
        stress: Number.isFinite(recStress) ? recStress * 10 : toNum(p.stress, 0),
        sleep: rec.sleep || p.sleep,
        note: rec.record_text || p.note,
        latestRecord: rec,
        latestAnalysis: {
          risk_level: rec.backend_risk_level || '',
          risk_score: rec.backend_risk_score || 0,
          emotion_label: rec.backend_emotion_label || '',
          key_phrases_payload: rec.backend_key_phrases_payload || null,
        },
        weeklyRecords: weekly,
        self_report: {
          stress_0_10: Number.isFinite(recStress) ? recStress : toNum(p.self_report?.stress_0_10, 0),
          mood: rec.mood || p.self_report?.mood || "normal",
          sleep: rec.sleep || p.self_report?.sleep || "orta",
          note: rec.record_text || p.self_report?.note || "",
        },
        weeklyStress: weekly.length ? weekly.map(x => toNum(x?.stress, 0)) : undefined,
      };
    });
  }




  function getInitials(fullName){
    if(!fullName) return "";
    const parts = String(fullName).trim().split(/\s+/).filter(Boolean);
    if(parts.length === 0) return "";
    if(parts.length === 1) return parts[0].substring(0,2).toUpperCase();
    return (parts[0][0] + parts[parts.length-1][0]).toUpperCase();
  }

  function formatTimestampLabel(ts){
    const raw = Number(ts || 0);
    if(!raw) return "—";
    const date = new Date(raw * 1000);
    if(Number.isNaN(date.getTime())) return "—";
    return date.toLocaleString("tr-TR", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function patientByName(name){
    return (listItems || patientsMerged || patients || []).find(p => p.name === name);
  }

  function buildConstantTrend(mood, stress){
    const safeMood = Number.isFinite(Number(mood)) ? Number(mood) : 0;
    const safeStress = Math.max(0, Math.min(10, toNum(stress, 0)));
    const moodW = Array(7).fill(Number(safeMood.toFixed(2)));
    const stressW = Array(7).fill(Number(safeStress.toFixed(1)));
    const moodM = Array(4).fill(Number(safeMood.toFixed(2)));
    const stressM = Array(4).fill(Number(safeStress.toFixed(1)));
    return { moodW, stressW, moodM, stressM };
  }

  function buildTrendFromWeeklyRecords(records, fallbackMood, fallbackStress){
    if(!Array.isArray(records) || !records.length) return null;
    const rows = records.slice(-7);
    const moodW = rows.map(item => {
      if(typeof item?.mood_score === "number") return Number(item.mood_score.toFixed(2));
      return Number(moodScoreFromLabel(item?.mood || "", fallbackMood).toFixed(2));
    });
    const stressW = rows.map(item => Math.max(0, Math.min(10, Number(item?.stress ?? fallbackStress ?? 0))));
    const paddedMood = Array(Math.max(0, 7 - moodW.length)).fill(moodW[0] ?? toNum(fallbackMood, 0)).concat(moodW);
    const paddedStress = Array(Math.max(0, 7 - stressW.length)).fill(stressW[0] ?? toNum(fallbackStress, 0)).concat(stressW);
    const moodM = [paddedMood[0], paddedMood[2], paddedMood[4], paddedMood[6]].map(v => Number(Number(v).toFixed(2)));
    const stressM = [paddedStress[0], paddedStress[2], paddedStress[4], paddedStress[6]].map(v => Number(Number(v).toFixed(1)));
    return {
      moodW: paddedMood.map(v => Number(Number(v).toFixed(2))),
      stressW: paddedStress.map(v => Number(Number(v).toFixed(1))),
      moodM,
      stressM,
    };
  }

  function riskBadgeFromLevel(level){
    const m = String(level||'').toUpperCase();
    if(m === 'HIGH') return 'warn';
    if(m === 'MEDIUM') return 'mid';
    return 'ok';
  }

  function riskLabelTr(level){
    const m = String(level||'').toUpperCase();
    if(m === 'HIGH') return 'Yüksek';
    if(m === 'MEDIUM') return 'Orta';
    if(m === 'LOW') return 'Düşük';
    return level || 'Stabil';
  }

  function moodScoreFromLabel(label, fallback=0){
    const l = String(label||'').toLowerCase();
    if(l.includes('distressed')) return -0.55;
    if(l.includes('negative') || l.includes('negatif')) return -0.38;
    if(l.includes('positive') || l.includes('pozitif')) return 0.42;
    if(l.includes('neutral') || l.includes('nötr')) return 0.04;
    return Number(fallback || 0);
  }

  function normalizeHistorySnapshot(name, p){
    const raw = dailyHistories[name];
    if(raw && Array.isArray(raw.entries) && raw.entries.length){
      const latest = raw.entries[0];
      return {
        stress: toNum(latest.stress ?? p?.self_report?.stress_0_10, 0),
        mood: latest.mood || p?.self_report?.mood || 'normal',
        sleep: latest.sleep || p?.self_report?.sleep || p?.sleep || 'orta',
        voice: latest.voice || latest.record_text || p?.self_report?.note || p?.note || '',
        text: latest.voice || latest.record_text || p?.self_report?.note || p?.note || '',
        analysis: latest.analysis || p?.latestAnalysis || null,
      };
    }
    const sr = p?.self_report || {};
    return {
      stress: toNum(sr.stress_0_10, 0),
      mood: sr.mood || 'normal',
      sleep: sr.sleep || p?.sleep || 'orta',
      voice: sr.note || p?.note || '',
      text: sr.note || p?.note || '',
      analysis: p?.latestAnalysis || null,
    };
  }

  function badgeClass(level){
    if(level === "mid") return "badgex mid";
    if(level === "warn") return "badgex warn";
    return "badgex ok";
  }

  // Fallback insight builder. Backend full-analysis varsa o veri önceliklidir.
  function deriveInsights(p){
    const mood = Number(p.mood ?? 0);
    const stress = toNum(p.stress, 0);
    const sleepTxt = String(p.sleep ?? "").toLowerCase();

    const lowSleep = (sleepTxt.includes("çok") && sleepTxt.includes("düş")) || sleepTxt.includes("çok düşük") || sleepTxt.includes("düşük");
    const highStress = stress >= 70;
    const midStress = stress >= 40 && stress < 70;

    let headline = "Stabil";
    const signals = [];
    const next = [];

    if(mood >= 0.6){
      headline = "Pozitif İyileşme";
      signals.push("Duygu durumu belirgin şekilde olumlu (mood yüksek)");
      if(midStress || highStress) signals.push("Stres dönemsel yükselse de genel trend iyi");
      next.push("Mevcut rutini koru, küçük hedefler ile pekiştir");
      next.push("Gün sonu kısa nefes egzersizi (2–3 dk) öner");
    }else if(mood <= -0.3){
      headline = "Kritik Sinyal";
      signals.push("Negatif duygu durumu artmış (mood düşük)");
      next.push("Kısa değerlendirme planla — 10 dakikalık check-in");
      next.push("Tetikleyicileri not aldır; uyku hijyeni mini plan");
    }else{
      headline = "Dengeli";
      signals.push("Duygu durumu dalgalı ama kontrol edilebilir");
      next.push("Rutin + takip: 3 gün üst üste kayıt hedefi");
      next.push("Stres yükselirse kısa yürüyüş / esneme öner");
    }

    if(highStress){
      signals.push("Yoğun stres sinyali (≥ %70)");
      next.push("Stres kaynağına göre mikro eylem: 1 küçük adım");
    }else if(midStress){
      signals.push("Orta stres seviyesi (%40–69)");
    }else if(stress > 0){
      signals.push("Stres düşük/normal aralıkta");
    }

    if(lowSleep && p.sleep && p.sleep !== "—"){
      signals.push("Uyku kalitesinde düşüş sinyali");
      next.push("Uyku öncesi ekran süresini azalt + sabit yatış saati");
    }

    return {
      headline,
      signals: signals.slice(0,4),
      next: next.slice(0,3)
    };
  }

  let __quickStressChart = null;

  function renderQuickStressChart(p){
    const el = document.getElementById("stressQuickChart");
    if(!el || typeof window.Chart === "undefined") return;
    try{ if(__quickStressChart){ __quickStressChart.destroy(); } }catch(_){}
    const trend = getPatientTrend(p.name).stressW.map(v=> Math.round(v));
    __quickStressChart = new Chart(el, {
      type: "line",
      data: { labels: ["Pzt","Sal","Çar","Per","Cum","Cmt","Paz"], datasets: [{ label: "Stres (0–10)", data: trend, tension: 0.35 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { min: 0, max: 10 } } }
    });
  }

  