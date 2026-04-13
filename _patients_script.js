

  const patients = [
    {
      id: "P-102", name: "Mert Korkmaz", last: "Bugün 09:40", risk: "Düşük", badge: "ok",
      mood: 0.62, stress: 24, sleep: "İyi", themes: ["umut", "denge", "rahat uyku"],
      note: "Stres düşük, uyku dengeli ve duygusal görünüm pozitif. Düzenli ilerleme sürüyor.",
      self_report: {stress_0_10: 3, mood: "mutlu", sleep: "iyi", energy: "iyi", appetite: "normal", focus: "iyi", social: "iyi", trigger: "belirgin tetikleyici yok", coping: "yürüyüş + nefes egzersizi"}
    },
    {
      id: "P-205", name: "Mehmet Onur Çoban", last: "Dün 21:15", risk: "Stabil", badge: "ok",
      mood: 0.08, stress: 44, sleep: "Normal", themes: ["rutin", "denge", "iş takibi"],
      note: "Belirgin risk sinyali yok. Günlük iş yükü var ancak işlevsellik korunuyor.",
      self_report: {stress_0_10: 5, mood: "normal", sleep: "orta", energy: "orta", appetite: "normal", focus: "orta", social: "orta", trigger: "iş yoğunluğu", coping: "planlama"}
    },
    {
      id: "P-311", name: "Hızır Acil", last: "Bugün 11:02", risk: "Yüksek", badge: "warn",
      mood: -0.52, stress: 86, sleep: "Çok Düşük", themes: ["panik", "göğüs sıkışması", "uykusuzluk"],
      note: "Yoğun stres, belirgin uyku bozulması ve negatif duygu durumu bir arada. Yakın takip önerilir.",
      self_report: {stress_0_10: 9, mood: "gergin", sleep: "kötü", energy: "düşük", appetite: "az", focus: "çok düşük", social: "az", trigger: "ani panik hissi", coping: "nefes egzersizi + destek kişisi"}
    },
    {
      id: "P-404", name: "Ali Anıl Lüle", last: "2 gün önce", risk: "Stabil", badge: "ok",
      mood: 0.03, stress: 38, sleep: "Normal", themes: ["iş", "odak", "plan"],
      note: "Genel görünüm dengeli. Dönemsel iş yükü dışında belirgin bir bozulma görünmüyor.",
      self_report: {stress_0_10: 4, mood: "normal", sleep: "orta", energy: "orta", appetite: "normal", focus: "orta", social: "orta", trigger: "teslim tarihi", coping: "iş planı"}
    },
    {
      id: "P-512", name: "Ayşe Yıldırım", last: "Bugün 08:55", risk: "Orta", badge: "mid",
      mood: -0.18, stress: 57, sleep: "Düşük", themes: ["yorgunluk", "kaygı", "aile"],
      note: "Uyku düşüklüğü ve orta düzey stres birlikte ilerliyor. İzlem ve kısa görüşme faydalı olabilir.",
      self_report: {stress_0_10: 6, mood: "üzgün", sleep: "orta", energy: "düşük", appetite: "az", focus: "orta", social: "az", trigger: "aile gündemi", coping: "yakın biriyle konuşma"}
    },
    {
      id: "P-533", name: "Seda Tuncer", last: "Dün 19:10", risk: "Düşük", badge: "ok",
      mood: 0.28, stress: 29, sleep: "İyi", themes: ["sakinlik", "rutin", "nefes"],
      note: "Kaygı sinyali düşük. Günlük işlevsellik ve uyku düzeni korunuyor.",
      self_report: {stress_0_10: 3, mood: "normal", sleep: "iyi", energy: "iyi", appetite: "normal", focus: "iyi", social: "iyi", trigger: "yok", coping: "nefes egzersizi"}
    },
    {
      id: "P-547", name: "Burak Demir", last: "Bugün 10:25", risk: "Orta", badge: "mid",
      mood: -0.21, stress: 63, sleep: "Düşük", themes: ["trafik", "gerginlik", "baş ağrısı"],
      note: "Stres orta-üst bantta. Uyku ve dikkat alanında hafif bozulma sinyali var.",
      self_report: {stress_0_10: 7, mood: "gergin", sleep: "orta", energy: "orta", appetite: "yüksek", focus: "orta", social: "orta", trigger: "trafik", coping: "müzik + yürüyüş"}
    },
    {
      id: "P-561", name: "Ece Kaya", last: "Dün 23:05", risk: "Düşük", badge: "ok",
      mood: 0.22, stress: 26, sleep: "İyi", themes: ["aile", "şükran", "denge"],
      note: "Duygu dengeli ve sosyal destek güçlü. Düşük risk görünümü korunuyor.",
      self_report: {stress_0_10: 3, mood: "mutlu", sleep: "iyi", energy: "iyi", appetite: "normal", focus: "iyi", social: "iyi", trigger: "aile gündemi", coping: "paylaşım"}
    },
    {
      id: "P-577", name: "Deniz Arslan", last: "Bugün 07:50", risk: "Orta", badge: "mid",
      mood: -0.16, stress: 54, sleep: "Düşük", themes: ["uykusuzluk", "kafein", "odak"],
      note: "Orta düzey stres ve uyku düşüklüğü birlikte seyrediyor. Kısa davranışsal düzenleme önerilir.",
      self_report: {stress_0_10: 6, mood: "normal", sleep: "kötü", energy: "düşük", appetite: "normal", focus: "düşük", social: "az", trigger: "geç yatma", coping: "ekran azaltma"}
    },
    {
      id: "P-588", name: "Gökhan Yılmaz", last: "3 gün önce", risk: "Stabil", badge: "ok",
      mood: 0.01, stress: 41, sleep: "Normal", themes: ["iş", "plan", "takip"],
      note: "Stres yönetilebilir düzeyde. Genel görünüm stabil ve işlevsel.",
      self_report: {stress_0_10: 5, mood: "normal", sleep: "orta", energy: "orta", appetite: "normal", focus: "orta", social: "orta", trigger: "iş yoğunluğu", coping: "plan"}
    },
    {
      id: "P-599", name: "Ceren Aksoy", last: "Dün 14:30", risk: "Düşük", badge: "ok",
      mood: 0.31, stress: 22, sleep: "İyi", themes: ["spor", "rutin", "motivasyon"],
      note: "Aktivite ve motivasyon iyi. Düşük stres ve olumlu duygu durumu korunuyor.",
      self_report: {stress_0_10: 2, mood: "mutlu", sleep: "iyi", energy: "iyi", appetite: "normal", focus: "iyi", social: "iyi", trigger: "yok", coping: "spor"}
    },
    {
      id: "P-610", name: "Kaan Özcan", last: "5 gün önce", risk: "Stabil", badge: "ok",
      mood: -0.02, stress: 46, sleep: "Normal", themes: ["yoğunluk", "erteleme", "hedef"],
      note: "Duygu durumu nötr, stres yönetilebilir düzeyde. Rutin takip yeterli görünüyor.",
      self_report: {stress_0_10: 5, mood: "normal", sleep: "orta", energy: "orta", appetite: "normal", focus: "orta", social: "az", trigger: "erteleme", coping: "küçük adımlar"}
    }
  ];

  // Master list (12 danışan) – KPI & drawer list use the same names for demo consistency
  const allNames = [
    "Mert Korkmaz","Mehmet Onur Çoban","Hızır Acil","Ali Anıl Lüle",
    "Ayşe Yıldırım","Seda Tuncer","Burak Demir","Ece Kaya",
    "Deniz Arslan","Gökhan Yılmaz","Ceren Aksoy","Kaan Özcan"
  ];

  // Drawer list uses 12 names; only first 4 have full demo analytics
  const listItems = allNames.map((name, i) => {
    const found = patients.find(p => p.name === name);
    if(found) return found;
    // lightweight placeholder (still clickable)
    return {
      id: "P-" + String(500 + i).padStart(3,"0"),
      name,
      last: "—",
      risk: "Stabil",
      badge: "ok",
      mood: 0.00,
      stress: 0,
      sleep: "—",
      themes: ["—"],
      note: "Demo: bu danışan için örnek analiz verisi gösterilmiyor."
    };
  });


  const patientList = document.getElementById("patientList");
  const patientDetail = document.getElementById("patientDetail");
  const patientSearch = document.getElementById("patientSearch");

  // Theme preference map coming from server (demo: theme_prefs.json)
  let ptmData = {};
  try{
    ptmData = JSON.parse(document.getElementById("ptm").textContent);
  }catch(e){}
  window.__PATIENT_THEME_MAP__ = ptmData;

  function badgeClass(level){
    return level === "ok" ? "badgex ok" : "badgex warn";
  }

  // Demo "psikoloji analizi" türetimi (basit heuristik).
  // Bu fonksiyonun yokluğu renderDetail() içinde ReferenceError üretip
  // danışan kartlarının hiç oluşmamasına neden oluyordu.
  function deriveInsights(p){
    const mood = Number(p.mood ?? 0);
    const stress = Number(p.stress ?? 0);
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
      next.push("Kısa değerlendirme planla (demo) — 10 dakikalık check-in");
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
      next.push("Uyku öncesi ekran süresini azalt (demo) + sabit yatış saati");
    }

    return {
      headline,
      signals: signals.slice(0,4),
      next: next.slice(0,3)
    };
  }

  function renderDetail(p){
    patientDetail.innerHTML = `
      <div class="cardx" style="border-radius:18px; overflow:hidden;">
        <div class="cardx-head d-flex align-items-center justify-content-between">
          <div class="d-flex align-items-center gap-2">
            <div class="avatar">${p.name.split(" ").join("").slice(0,2)}</div>
            <div>
              <div style="font-weight:900;">${p.name} (ID: ${p.id})</div>
              <div class="muted" style="font-size:13px;">Son kayıt: ${p.last} • <span style="font-weight:900;">Tema:</span> ${((window.__PATIENT_THEME_MAP__||{})[p.name]||"—")}</div>
            </div>
          </div>
          <span class="${badgeClass(p.badge)}">${p.risk} Risk</span>
        </div>
        <div class="cardx-body">
          <div class="row g-2">
            <div class="col-12 col-md-4">
              <div class="kpi">
                <div class="label">Mood</div>
                <div class="value">${p.mood > 0 ? "+" : ""}${p.mood.toFixed(2)}</div>
              </div>
            </div>
            <div class="col-12 col-md-4">
              <div class="kpi">
                <div class="label">Stres</div>
                <div class="value">${p.stress}%</div>
              </div>
            </div>
            <div class="col-12 col-md-4">
              <div class="kpi">
                <div class="label">Uyku</div>
                <div class="value">${p.sleep}</div>
              </div>
            </div>
          </div>

          ${p.self_report ? `
          <div class="mt-2 p-3" style="border:1px solid var(--line); border-radius:18px;">
            <div class="muted" style="font-weight:900; font-size:12px;">Son Self‑Report (KVKK uyumlu)</div>
            <div class="mt-1" style="display:grid; gap:6px;">
              <div class="muted" style="font-weight:800;">• Stres: ${p.self_report.stress_0_10}/10</div>
              <div class="muted" style="font-weight:800;">• Duygu: ${p.self_report.mood}</div>
              <div class="muted" style="font-weight:800;">• Uyku: ${p.self_report.sleep}</div>
              ${p.self_report.note ? `<div class="muted" style="font-weight:800;">• Not: ${p.self_report.note}</div>` : ``}
            </div>
          </div>` : ``}

          <div class="mt-3">
            <div class="muted" style="font-weight:900; font-size:12px;">Temalar</div>
            <div>${p.themes.map(t => `<span class="badgex ok me-1 mb-1">${t}</span>`).join("")}</div>
                    <div class="mt-3 p-3" style="border:1px dashed var(--line); border-radius:18px; background: rgba(0,0,0,.02);">
            ${(() => {
              const ins = deriveInsights(p);
              return `
                <div class="d-flex align-items-center justify-content-between flex-wrap gap-2">
                  <div class="muted" style="font-weight:900; font-size:12px;">Psikoloji Analizi • Özet</div>
                  <span class="badgex ok" style="border-radius:999px;">${ins.headline}</span>
                </div>
                <div class="mt-2" style="display:grid; gap:6px;">
                  ${ins.signals.map(s => `<div class="muted" style="font-weight:800;">• ${s}</div>`).join("")}
                </div>
                <div class="mt-2">
                  <div class="muted" style="font-weight:900; font-size:12px;">Önerilen Sonraki Adım</div>
                  <div class="mt-1" style="display:grid; gap:6px;">
                    ${ins.next.map(s => `<div style="font-weight:800;">→ ${s}</div>`).join("")}
                  </div>
                </div>
              `;
            })()}
          </div>
          <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:16px; background: rgba(14,90,167,0.03);">
            <div class="muted" style="font-weight:900; font-size:12px;">Hızlı Not</div>
            <div class="muted" style="font-size:13px;">${p.note}</div>
          </div>

          <div class="d-flex gap-2 mt-3">
            <button class="btn btn-soft w-100 js-detail" type="button" data-pid="${p.id}">Detay</button>
          </div>
        </div>
      </div>
    `;
  }

  function renderList(items){
    patientList.innerHTML = "";
    items.forEach((p, idx) => {
      const a = document.createElement("button");
      a.type = "button";
      a.className = "list-group-item list-group-item-action d-flex align-items-center justify-content-between";
      const theme = (ptmData[p.name] || "—");
      a.innerHTML = `
        <div>
          <div style="font-weight:900;">${p.name}</div>
          <div class="muted" style="font-size:12px;">${p.id} • ${p.last} • <span style="font-weight:900;">Tema:</span> ${theme}</div>
        </div>
        <span class="${badgeClass(p.badge)}">${p.risk}</span>
      `;
      a.addEventListener("click", () => {
        renderDetail(p);
        // close drawer on selection
        const drawerEl = document.getElementById("patientDrawer");
        const oc = bootstrap.Offcanvas.getInstance(drawerEl) || new bootstrap.Offcanvas(drawerEl);
        oc.hide();
      });
      patientList.appendChild(a);
    });
  }

  patientSearch.addEventListener("input", (e) => {
    const q = (e.target.value || "").toLowerCase().trim();
    const filtered = listItems.filter(p => (p.name + " " + p.id).toLowerCase().includes(q));
    renderList(filtered);
  });

  // Participation KPI: 10/12 => kırmızı, eşitse lacivert
  const done = 10, total = 12;
  const pct = Math.round((done/total)*100);
  document.getElementById("kpiParticipationValue").textContent = `${done}/${total} • %${pct}`;
  const kpi = document.getElementById("kpiParticipation");
  if(done === total){
    kpi.classList.remove("danger");
    kpi.classList.add("okay");
  }else{
    kpi.classList.remove("okay");
    kpi.classList.add("danger");
  }

  function openDetailModal(p){
    window.__CURRENT_PATIENT__ = p;
    const theme = ((window.__PATIENT_THEME_MAP__||{})[p.name]||"—");
    document.getElementById("mpdTitle").textContent = p.name + " • Detay";
    document.getElementById("mpdSub").textContent = p.id + " • Tema: " + theme + " • Son kayıt: " + p.last;
    const h = dailyHistories[p.name];
    const riskReasons = buildRiskReasons(p, h);
    const ew = buildEarlyWarnings(p, h);
    document.getElementById("mpdBody").innerHTML = `
      <div class="row g-2">
        <div class="col-12 col-md-4"><div class="kpi"><div class="label">Mood</div><div class="value">${p.mood > 0 ? "+" : ""}${p.mood.toFixed(2)}</div><div class="muted" style="font-size:12px; font-weight:800;">Skor</div></div></div>
        <div class="col-12 col-md-4"><div class="kpi"><div class="label">Stres</div><div class="value">${p.stress}%</div><div class="muted" style="font-size:12px; font-weight:800;">Skor</div></div></div>
        <div class="col-12 col-md-4"><div class="kpi"><div class="label">Uyku</div><div class="value">${p.sleep}</div><div class="muted" style="font-size:12px; font-weight:800;">Durum</div></div></div>
      </div>
      <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;">
        <div class="muted" style="font-weight:900; font-size:12px;">Özet (demo)</div>
        <div class="muted" style="font-size:13px;">${p.note}</div>
        <div class="mt-2">${p.themes.map(t => `<span class="badgex ok me-1 mb-1">${t}</span>`).join("")}</div>
      </div>
      ${h ? `
        <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;">
          <div class="muted" style="font-weight:900; font-size:12px;">Günlük Kayıt Ek Verileri</div>
          <div class="mt-2" style="display:grid; gap:8px;">
            <div class="d-flex justify-content-between" style="border:1px solid var(--line); border-radius:14px; padding:8px 10px;"><div style="font-weight:900;">Stres</div><div class="muted" style="font-weight:900;">${h.stress}/10</div></div>
            <div class="d-flex justify-content-between" style="border:1px solid var(--line); border-radius:14px; padding:8px 10px;"><div style="font-weight:900;">Duygu durumu</div><div class="muted" style="font-weight:900;">${h.mood}</div></div>
            <div class="d-flex justify-content-between" style="border:1px solid var(--line); border-radius:14px; padding:8px 10px;"><div style="font-weight:900;">Uyku</div><div class="muted" style="font-weight:900;">${h.sleep}</div></div>
          </div>
        </div>
      ` : ``}
      <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px; background: rgba(240,180,0,0.06);">
        <div class="d-flex align-items-center justify-content-between flex-wrap gap-2">
          <div class="muted" style="font-weight:900; font-size:12px;">Erken Uyarı Sinyalleri</div>
          <span class="badgex ${ew.levelClass}" style="border-radius:999px;">${ew.levelText}</span>
        </div>
        <div class="mt-2" style="display:grid; gap:6px;">
          ${ew.items.map(s=>`<div style="font-weight:900;">• ${s}</div>`).join('')}
        </div>
      </div>
      <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;">
        <div class="muted" style="font-weight:900; font-size:12px;">Risk Gerekçeleri (demo)</div>
        <div class="mt-2">${riskReasons.map(r=>`<span class="badgex warn me-1 mb-1">${r}</span>`).join('')}</div>
        <div class="muted mt-2" style="font-size:12px;">Not: Bu çıkarımlar destek amaçlıdır; tanı/teşhis değildir.</div>
      </div>
      <div class="mt-3 d-grid" style="gap:10px;">
        <a class="btn btn-soft" href="/doctor/record/?pid=${encodeURIComponent(p.id)}">Günlük Kayıt</a>
        <button class="btn btn-soft js-open-history" type="button" data-name="${p.name}">📜 Günlük Kayıt Geçmişi</button>
        <a class="btn btn-grad" href="/doctor/chat/?pid=${encodeURIComponent(p.id)}">Sohbet</a>
      </div>
    `;
    new bootstrap.Modal(document.getElementById("modalPatientDetail")).show();
  }

  // Daily record transcripts (demo) used by the participation list
  const dailyHistories = {
    "Mert Korkmaz": {
      voice: "Bugün daha sakin hissettim. Kısa yürüyüş ve nefes egzersizi iyi geldi.",
      stress: 3, mood: "mutlu", sleep: "iyi",
      qa: [["Tetikleyici","Belirgin tetikleyici yok"],["Enerji","7/10"],["İştah","normal"],["Odak","iyi"],["Sosyal","iyi"],["Destek","yürüyüş + nefes"]]
    },
    "Mehmet Onur Çoban": {
      voice: "Günüm yoğun geçti ama planlı ilerledim, kontrol duygum korundu.",
      stress: 5, mood: "normal", sleep: "orta",
      qa: [["Tetikleyici","İş yoğunluğu"],["Enerji","5/10"],["İştah","normal"],["Odak","orta"],["Sosyal","orta"],["Destek","planlama"]]
    },
    "Hızır Acil": {
      voice: "Bugün panik hissi arttı. Göğsümde sıkışma ve uyku bölünmesi yaşadım.",
      stress: 9, mood: "gergin", sleep: "kötü",
      qa: [["Tetikleyici","Ani panik hissi"],["Enerji","2/10"],["İştah","az"],["Odak","çok düşük"],["Sosyal","az"],["Destek","nefes egzersizi + destek kişisi"]]
    },
    "Ali Anıl Lüle": {
      voice: "Yoğundum ama günü planlayınca toparladım.",
      stress: 4, mood: "normal", sleep: "orta",
      qa: [["Tetikleyici","Teslim tarihi"],["Enerji","5/10"],["İştah","normal"],["Odak","orta"],["Sosyal","orta"],["Destek","iş planı"]]
    },
    "Ayşe Yıldırım": {
      voice: "Aileyle ilgili düşünceler biraz yordu, akşam üstü yorgunluk arttı.",
      stress: 6, mood: "üzgün", sleep: "orta",
      qa: [["Tetikleyici","Aile gündemi"],["Enerji","4/10"],["İştah","az"],["Odak","orta"],["Sosyal","az"],["Destek","yakın biriyle konuşma"]]
    },
    "Seda Tuncer": {
      voice: "Bugün genel olarak sakindim. Rutinimi korumak iyi geldi.",
      stress: 3, mood: "normal", sleep: "iyi",
      qa: [["Tetikleyici","Yok"],["Enerji","7/10"],["İştah","normal"],["Odak","iyi"],["Sosyal","iyi"],["Destek","nefes egzersizi"]]
    },
    "Burak Demir": {
      voice: "Trafik ve yetişme telaşı beni gereğinden fazla gerdi.",
      stress: 7, mood: "gergin", sleep: "orta",
      qa: [["Tetikleyici","Trafik"],["Enerji","5/10"],["İştah","yüksek"],["Odak","orta"],["Sosyal","orta"],["Destek","müzik + yürüyüş"]]
    },
    "Ece Kaya": {
      voice: "Bugün ailemle vakit geçirmek iyi hissettirdi. Genel olarak dengeliydim.",
      stress: 3, mood: "mutlu", sleep: "iyi",
      qa: [["Tetikleyici","Yok"],["Enerji","7/10"],["İştah","normal"],["Odak","iyi"],["Sosyal","iyi"],["Destek","paylaşım"]]
    },
    "Deniz Arslan": {
      voice: "Geç yatınca sabah zorlandım. Gün içinde dikkatimi toplamakta güçlük çektim.",
      stress: 6, mood: "normal", sleep: "kötü",
      qa: [["Tetikleyici","Geç yatma"],["Enerji","3/10"],["İştah","normal"],["Odak","düşük"],["Sosyal","az"],["Destek","ekran azaltma"]]
    },
    "Gökhan Yılmaz": {
      voice: "İş temposu yoğundu ama plan dahilinde ilerledi.",
      stress: 5, mood: "normal", sleep: "orta",
      qa: [["Tetikleyici","İş yoğunluğu"],["Enerji","5/10"],["İştah","normal"],["Odak","orta"],["Sosyal","orta"],["Destek","plan"]]
    },
    "Ceren Aksoy": {
      voice: "Spor yapmak ve kısa yürüyüşler günümü toparladı.",
      stress: 2, mood: "mutlu", sleep: "iyi",
      qa: [["Tetikleyici","Yok"],["Enerji","8/10"],["İştah","normal"],["Odak","iyi"],["Sosyal","iyi"],["Destek","spor"]]
    },
    "Kaan Özcan": {
      voice: "Biraz erteleme yaşadım ama küçük adımlarla toparladım.",
      stress: 5, mood: "normal", sleep: "orta",
      qa: [["Tetikleyici","Erteleme"],["Enerji","5/10"],["İştah","normal"],["Odak","orta"],["Sosyal","az"],["Destek","küçük adımlar"]]
    }
  };

  // --- Early warning & risk explanations (demo helpers) ---
  function buildRiskReasons(p, h){
    const out = [];
    if(p.badge === 'warn' || (p.risk||'').toLowerCase().includes('yüksek')) out.push('Yüksek risk rozeti');
    if(Number(p.stress) >= 70) out.push('Stres skoru: ' + p.stress + '%');
    if((p.sleep||'').toLowerCase().includes('çok') || (p.sleep||'').toLowerCase().includes('düşük')) out.push('Uyku sinyali: ' + p.sleep);
    if(typeof p.mood === 'number' && p.mood < -0.35) out.push('Duygu durumu eğilimi negatif');
    if(h && h.stress) out.push('Self-report stres: ' + h.stress + '/10');
    if(h && h.mood) out.push('Self-report duygu: ' + h.mood);
    if(h && h.sleep) out.push('Self-report uyku: ' + h.sleep);
    if(h && (h.text||'').match(/kayg|panik|uykusuz|nefes|sıkış|umutsuz/i)) out.push('Metin sinyali: kaygı/uyku bozulması');
    // fallback
    if(out.length === 0) out.push('Stabil; belirgin risk sinyali yok');
    return out;
  }

  function buildEarlyWarnings(p, h){
    const warn = [];
    if(h && Number(h.stress) >= 8) warn.push({k:'yüksek stres', v:h.stress + '/10'});
    if(h && (h.sleep||'').toLowerCase() === 'kötü') warn.push({k:'uyku bozulması', v:'kötü'});
    if((p.sleep||'').toLowerCase().includes('çok düşük')) warn.push({k:'uyku', v:p.sleep});
    if(Number(p.stress) >= 80) warn.push({k:'stres', v:p.stress + '%'});
    if(warn.length === 0) warn.push({k:'erken uyarı', v:'yok'});
    return warn;
  }

  function openSessionPrep(){
    const p = window.__CURRENT_PATIENT__;
    if(!p) return;
    const h = dailyHistories[p.name];
    document.getElementById('mspTitle').textContent = p.name + ' • Seans Hazırlığı';

    const reasons = buildRiskReasons(p, h);
    const warnings = buildEarlyWarnings(p, h);

    const suggestedQuestions = [
      'Son 24 saatte kaygını en çok tetikleyen olay neydi?',
      'Bugün bedeninde en baskın his (gerilim/çarpıntı/sıkışma) var mı?',
      'Uykuya dalma mı yoksa gece uyanma mı daha çok sorun oldu?',
      'Bugün seni rahatlatan bir şey oldu mu? (kısa örnek)',
      'Önümüzdeki 24 saatte "küçük ama işe yarar" bir hedef koyabilir misin?'
    ];

    const recommendedActions = [
      'Kısa check-in (5 dk): risk sinyali + güvenlik planı hatırlatma',
      'Uyku hijyeni mini plan (2 madde): ekran/katkı kafein/ritüel',
      'Duygu etiketleme: duygu + düşünce + davranış zinciri (CBT)',
      'Gerekirse acil destek hatırlatma (kriz halinde 112 / yakın destek)'
    ];

    const body = `
      <div class="cardx p-3" style="border-radius:18px;">
        <div class="d-flex align-items-start justify-content-between gap-3">
          <div>
            <div style="font-weight:1000;">Özet</div>
            <div class="muted" style="font-size:13px;">Bu ekran demo vitrinidir. Tanı/teşhis koymaz; karar hekimindir.</div>
          </div>
          <div class="chip ${p.badge}">${p.risk}</div>
        </div>

        <div class="mt-3" style="display:grid; grid-template-columns: 1fr 1fr; gap:12px;">
          <div class="cardx p-3" style="border-radius:16px;">
            <div style="font-weight:1000;">Erken Uyarı Sinyalleri</div>
            <div class="mt-2" style="display:grid; gap:6px;">
              ${warnings.map(w=>`<div class="d-flex justify-content-between"><span class="muted">${w.k}</span><span style="font-weight:900;">${w.v}</span></div>`).join('')}
            </div>
          </div>
          <div class="cardx p-3" style="border-radius:16px;">
            <div style="font-weight:1000;">Risk Gerekçeleri</div>
            <ul class="mt-2" style="margin:0; padding-left:18px;">
              ${reasons.map(r=>`<li>${escapeHtml(r)}</li>`).join('')}
            </ul>
          </div>
        </div>

        <div class="mt-3" style="display:grid; grid-template-columns: 1fr 1fr; gap:12px;">
          <div class="cardx p-3" style="border-radius:16px;">
            <div style="font-weight:1000;">Önerilen Sorular</div>
            <ol class="mt-2" style="margin:0; padding-left:18px;">
              ${suggestedQuestions.map(q=>`<li>${escapeHtml(q)}</li>`).join('')}
            </ol>
          </div>
          <div class="cardx p-3" style="border-radius:16px;">
            <div style="font-weight:1000;">Önerilen Aksiyonlar</div>
            <ul class="mt-2" style="margin:0; padding-left:18px;">
              ${recommendedActions.map(a=>`<li>${escapeHtml(a)}</li>`).join('')}
            </ul>
          </div>
        </div>

        <div class="mt-3 cardx p-3" style="border-radius:16px;">
          <div style="font-weight:1000;">Seans Notu (Demo)</div>
          <textarea class="form-control" rows="3" style="border-radius:14px;" placeholder="Risk gerekçesi / hedef / izlenecek plan..."></textarea>
          <div class="muted mt-2" style="font-size:12px;">Notlar sadece demo amaçlıdır.</div>
        </div>
      </div>
    `;
    document.getElementById('mspBody').innerHTML = body;
    bootstrap.Modal.getOrCreateInstance(document.getElementById('modalSessionPrep')).show();
  }

  function markSessionPlanned(){
    // Demo: sadece UI geri bildirimi
    const btn = document.getElementById('btnSessionPrep');
    if(btn){
      btn.textContent = 'Seans Planlandı ✅';
      btn.disabled = true;
      setTimeout(()=>{ btn.textContent = 'Seans Hazırlığı'; btn.disabled = false; }, 2000);
    }
  }

  function escapeHtml(s){
    return (s||'').toString().replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  }

  function renderHistoryHtml(name){
    const h = dailyHistories[name];
    if(!h) return `<div class="muted" style="font-weight:900;">Bu danışan için demo kayıt bulunamadı.</div>`;
    const qaHtml = (h.qa||[]).map(([k,v])=>`<div class="d-flex justify-content-between" style="border:1px solid var(--line); border-radius:14px; padding:8px 10px;"><div style="font-weight:900;">${k}</div><div class="muted" style="font-weight:900;">${v}</div></div>`).join('');
    return `
      <div class="chat-body" style="min-height:auto; padding:0;">
        <div class="chat-date">Bugün</div>
        <div class="msg-row right"><div class="bubble outgoing">🎙️ Ses Kaydı (metin): ${h.voice}</div></div>
        <div class="msg-row left"><div class="bubble incoming">Kayıdını aldım. Teşekkür ederim. İstersen bugün 0–10 arası stres seviyeni yaz.</div></div>
        <div class="msg-row right"><div class="bubble outgoing">Stres: ${h.stress}/10</div></div>
        <div class="msg-row left"><div class="bubble incoming">Teşekkürler ✅ Şimdi tek kelimeyle bugün duygu durumun? (mutlu / normal / gergin / üzgün)</div></div>
        <div class="msg-row right"><div class="bubble outgoing">Duygu durumu: ${h.mood}</div></div>
        <div class="msg-row left"><div class="bubble incoming">Anladım. Uykun nasıldı? (iyi / orta / kötü)</div></div>
        <div class="msg-row right"><div class="bubble outgoing">Uyku: ${h.sleep}</div></div>
      </div>
      <div class="mt-3" style="display:grid; gap:8px;">${qaHtml}</div>
    `;
  }

  document.addEventListener('click', (e)=>{
    const btn = e.target.closest('.js-open-history');
    if(!btn) return;
    const name = btn.getAttribute('data-name');
    document.getElementById('mpdTitle').textContent = name + ' • Günlük Kayıt (geçmiş)';
    document.getElementById('mpdSub').textContent = 'Kayıt detayları (demo)';
    document.getElementById('mpdBody').innerHTML = renderHistoryHtml(name);
    new bootstrap.Modal(document.getElementById('modalPatientDetail')).show();
  });

  // KPI modal data (demo)
function pill(text, cls="ok"){
    return `<span class="badgex ${cls}" style="border-radius:999px;">${text}</span>`;
  }
  function fillKpiModals(){
    const totalEl = document.getElementById("totalList");
    if(totalEl){
      totalEl.innerHTML = allNames.map(n => `<div class="d-flex align-items-center justify-content-between" style="border:1px solid var(--line); border-radius:16px; padding:10px 12px;">
        <div style="font-weight:900;">${n}</div><div class="muted" style="font-size:12px;">Aktif</div>
      </div>`).join("");
    }
    const alertEl = document.getElementById("alertList");
    if(alertEl){
      const alerts = [
        {t:"Yüksek Stres Sinyali", d:"Hızır Acil • Stres %81 • Uyku çok düşük"},
        {t:"Eksik Kayıt", d:"2 danışan bugün kayıt bırakmadı (demo)"},
        {t:"Uyku Düşüşü", d:"Mert Korkmaz • Uyku: düşük • öneri: rutin"}
      ];
      alertEl.innerHTML = alerts.map(a => `<div class="p-3" style="border:1px solid var(--line); border-radius:18px;">
        <div style="font-weight:900;">${a.t}</div><div class="muted" style="font-size:13px;">${a.d}</div>
      </div>`).join("");
    }
    const partEl = document.getElementById("participationList");
    if(partEl){
      const doneNames = allNames.slice(0,10);
      const missNames = allNames.slice(10,12);
      partEl.innerHTML = `
        <div class="muted" style="font-size:12px; font-weight:900;">Kayıt bırakan (10)</div>
        ${doneNames.map(n => `
          <div class="d-flex align-items-center justify-content-between" style="border:1px solid var(--line); border-radius:16px; padding:10px 12px;">
            <div style="color: var(--ok); font-weight:900;">✓ ${n}</div>
            <button class="btn btn-soft btn-sm js-open-history" type="button" data-name="${n}" title="Günlük kayıt geçmişi" style="border-radius:999px; padding:6px 10px; font-weight:900;">📜</button>
          </div>
        `).join("")}
        <div class="mt-2 muted" style="font-size:12px; font-weight:900;">Eksik (2)</div>
        ${missNames.map(n => `<div style="border:1px solid var(--line); border-radius:16px; padding:10px 12px; color: var(--warn); font-weight:900;">• ${n}</div>`).join("")}
      `;
    }
    const durEl = document.getElementById("durationList");
    if(durEl){
      const secs = [7,5,9,6,6,4,8,5,7,6,5,6];
      durEl.innerHTML = allNames.map((n,i)=> `<div class="d-flex align-items-center justify-content-between" style="border:1px solid var(--line); border-radius:16px; padding:10px 12px;">
        <div style="font-weight:900;">${n}</div>
        <div class="muted" style="font-size:13px; font-weight:900;">${secs[i]} sn</div>
      </div>`).join("");
    }
  }

  // hook detail button click (delegated)
  // (some UI states render the button outside the patientDetail container)
  document.addEventListener("click", (e)=>{
    const btn = e.target.closest(".js-detail");
    if(!btn) return;
    const pid = btn.getAttribute("data-pid") || btn.dataset.pid;
    if(!pid) return;
    const p = patients.find(x=>x.id===pid);
    if(p) openDetailModal(p);
  });

  // fill KPI modals when opened
  ["modalTotal","modalAlerts","modalParticipation","modalDurations"].forEach(id=>{
    const el = document.getElementById(id);
    if(!el) return;
    el.addEventListener("show.bs.modal", fillKpiModals);
  });

  // init
  renderList(listItems);
  renderDetail(listItems[0]);
