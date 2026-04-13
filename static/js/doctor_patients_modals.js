function fillKpiModals(){
    const totalEl = document.getElementById("totalList");
    if(totalEl){
      totalEl.innerHTML = listItems.length ? listItems.map(p => `<div class="d-flex align-items-center justify-content-between" style="border:1px solid var(--line); border-radius:16px; padding:10px 12px;">
        <div style="font-weight:900;">${p.name}</div><div class="muted" style="font-size:12px;">${p.latestRecord && Object.keys(p.latestRecord).length ? 'Aktif' : 'Kayıt yok'}</div>
      </div>`).join("") : `<div class="muted" style="font-size:13px;">Henüz onaylı danışan bulunmuyor.</div>`;
      const totalTitle = document.getElementById("modalTotalTitle");
      if(totalTitle) totalTitle.textContent = `Toplam Danışan (${listItems.length})`;
    }
    const alertEl = document.getElementById("alertList");
    if(alertEl){
      const source = (listItems || patients || []).filter(pt => ['Yüksek','Orta'].includes(String(pt.risk||'')));
      const alerts = source.map((pt)=>{
        if(String(pt.risk||'') === 'Yüksek') return {t:"Yüksek Risk Sinyali", d:`${pt.name} • Stres %${pt.stress} • Uyku ${String(pt.sleep).toLowerCase()}`};
        if(String(pt.sleep).toLowerCase().includes('köt') || String(pt.sleep).toLowerCase().includes('düş')) return {t:"Uyku Bozulması", d:`${pt.name} • Uyku ${String(pt.sleep).toLowerCase()} • Tema: ${(pt.themes||[]).join(', ')}`};
        return {t:"Yakın Takip Önerisi", d:`${pt.name} • ${pt.risk} risk • Mood ${pt.mood > 0 ? '+' : ''}${Number(pt.mood||0).toFixed(2)}`};
      });
      alertEl.innerHTML = alerts.length ? alerts.map(a => `<div class="p-3" style="border:1px solid var(--line); border-radius:18px;">
        <div style="font-weight:900;">${a.t}</div><div class="muted" style="font-size:13px;">${a.d}</div>
      </div>`).join("") : `<div class="muted" style="font-size:13px;">Şu an ek uyarı bulunmuyor.</div>`;
      const ttl = document.getElementById('modalAlertsTitle');
      if(ttl) ttl.textContent = `Uyarılar (${alerts.length})`;
    }
    const partEl = document.getElementById("participationList");
    if(partEl){
      const doneItems = listItems.filter(p => p.latestRecord && Object.keys(p.latestRecord).length);
      const missItems = listItems.filter(p => !p.latestRecord || !Object.keys(p.latestRecord).length);
      partEl.innerHTML = listItems.length ? `
        <div class="muted" style="font-size:12px; font-weight:900;">Kayıt bırakan (${doneItems.length})</div>
        ${doneItems.map(p => `
          <div class="d-flex align-items-center justify-content-between" style="border:1px solid var(--line); border-radius:16px; padding:10px 12px;">
            <div style="color: var(--ok); font-weight:900;">✓ ${p.name}</div>
            <button class="btn btn-soft btn-sm js-open-history" type="button" data-name="${p.name}" title="Günlük kayıt geçmişi" style="border-radius:999px; padding:6px 10px; font-weight:900;">📜</button>
          </div>
        `).join("")}
        <div class="mt-2 muted" style="font-size:12px; font-weight:900;">Eksik (${missItems.length})</div>
        ${missItems.map(p => `<div style="border:1px solid var(--line); border-radius:16px; padding:10px 12px; color: var(--warn); font-weight:900;">• ${p.name}</div>`).join("")}
      ` : `<div class="muted" style="font-size:13px;">Katılım gösterecek danışan bulunmuyor.</div>`;
    }
    const durEl = document.getElementById("durationList");
    if(durEl){
      const durationRows = listItems.map(p => {
        const note = String(p.note || '');
        const secs = note ? Math.max(4, Math.min(20, Math.round(note.length / 18))) : 0;
        return `<div class="d-flex align-items-center justify-content-between" style="border:1px solid var(--line); border-radius:16px; padding:10px 12px;">
        <div style="font-weight:900;">${p.name}</div>
        <div class="muted" style="font-size:13px; font-weight:900;">${secs} sn</div>
      </div>`;
      });
      durEl.innerHTML = durationRows.length ? durationRows.join("") : `<div class="muted" style="font-size:13px;">Süre özeti için kayıt bulunmuyor.</div>`;
    }
  }

  // hook detail button click (delegated)
  // (some UI states render the button outside the patientDetail container)
  document.addEventListener("click", (e)=>{
    const btn = e.target.closest(".js-detail");
    if(!btn) return;
    const pid = btn.getAttribute("data-pid") || btn.dataset.pid;
    if(!pid) return;
    const p = (listItems || patients || []).find(x=>x.id===pid);
    if(p) openDetailModal(p);
  });

  // fill KPI modals when opened
  ["modalTotal","modalAlerts","modalParticipation","modalDurations"].forEach(id=>{
    const el = document.getElementById(id);
    if(!el) return;
    el.addEventListener("show.bs.modal", fillKpiModals);
  });

  // --- Charts.js: Haftalık / Aylık duygu trendleri ---
  let __weeklyChart = null;
  let __monthlyChart = null;

  function getPatientTrend(name){
    const p = patientByName(name);
    const trendFromPatient = buildTrendFromWeeklyRecords(
      p?.weeklyRecords || p?.latestRecord?.weekly,
      Number(p?.mood || 0),
      Math.round(Number(p?.stress || 0) / 10),
    );
    if(trendFromPatient){
      return trendFromPatient;
    }
    const h = dailyHistories[name];
    if(h && Array.isArray(h.entries) && h.entries.length){
      const entries = h.entries.slice().reverse();
      const moodMap = {mutlu:0.7, normal:0.1, gergin:-0.3, üzgün:-0.55, uzgun:-0.55};
      const moodW = entries.slice(-7).map(e => Number(moodMap[String(e.mood||'normal').toLowerCase()] ?? 0));
      const stressW = entries.slice(-7).map(e => Math.max(0, Math.min(10, Number(e?.stress ?? 0))));
      const padMood = Array(Math.max(0,7-moodW.length)).fill(moodW[0] ?? 0).concat(moodW);
      const padStress = Array(Math.max(0,7-stressW.length)).fill(stressW[0] ?? 0).concat(stressW);
      const moodM = [padMood[0], padMood[2], padMood[4], padMood[6]].map(v=>Number(v.toFixed(2)));
      const stressM = [padStress[0], padStress[2], padStress[4], padStress[6]].map(v=>Number(v.toFixed(1)));
      return { moodW: padMood.map(v=>Number(v.toFixed(2))), stressW: padStress.map(v=>Number(v.toFixed(1))), moodM, stressM };
    }
    if(!p){
      return buildConstantTrend(0, 0);
    }
    return buildConstantTrend(Number(p.mood || 0), Math.round(Number(p.stress || 0) / 10));
  }

function getClinicTrend(){
    const names = allNames && allNames.length ? allNames : patients.map(p=>p.name);
    const agg = { moodW: Array(7).fill(0), stressW: Array(7).fill(0), moodM: Array(4).fill(0), stressM: Array(4).fill(0) };
    names.forEach(n=>{
      const t = getPatientTrend(n);
      t.moodW.forEach((v,i)=> agg.moodW[i]+=v);
      t.stressW.forEach((v,i)=> agg.stressW[i]+=v);
      t.moodM.forEach((v,i)=> agg.moodM[i]+=v);
      t.stressM.forEach((v,i)=> agg.stressM[i]+=v);
    });
    const k = Math.max(1, names.length);
    Object.keys(agg).forEach(key=>{ agg[key] = agg[key].map(v=> v/k); });
    return agg;
  }

  function destroyCharts(){
    try{ if(__weeklyChart){ __weeklyChart.destroy(); __weeklyChart=null; } }catch(_){ }
    try{ if(__monthlyChart){ __monthlyChart.destroy(); __monthlyChart=null; } }catch(_){ }
  }

  function renderWeeklyReportCharts(scope, name){
    const hasChart = typeof window.Chart !== 'undefined';
    const cw = document.getElementById('chartWeekly');
    const cm = document.getElementById('chartMonthly');
    const fbW = document.getElementById('chartWeeklyFallback');
    const fbM = document.getElementById('chartMonthlyFallback');
    if(!cw || !cm) return;
    if(!hasChart){
      if(fbW) fbW.style.display = 'block';
      if(fbM) fbM.style.display = 'block';
      return;
    }
    if(fbW) fbW.style.display = 'none';
    if(fbM) fbM.style.display = 'none';

    destroyCharts();
    const labelsW = ['Pzt','Sal','Çar','Per','Cum','Cmt','Paz'];
    const labelsM = ['1. Hafta','2. Hafta','3. Hafta','4. Hafta'];
    const t = (scope==='patient' && name) ? getPatientTrend(name) : getClinicTrend();

    __weeklyChart = new Chart(cw, {
      type: 'line',
      data: {
        labels: labelsW,
        datasets: [
          { label: 'Duygu Eğilimi (mood)', data: t.moodW, tension: 0.35 },
          { label: 'Stres (0–10)', data: t.stressW, tension: 0.35, yAxisID: 'y2' }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'top' } },
        scales: {
          y: { min: -1, max: 1, title: { display: true, text: 'Mood' } },
          y2: { position: 'right', min: 0, max: 10, grid: { drawOnChartArea: false }, title: { display: true, text: 'Stres' } }
        }
      }
    });

    __monthlyChart = new Chart(cm, {
      type: 'line',
      data: {
        labels: labelsM,
        datasets: [
          { label: 'Aylık Mood', data: t.moodM, tension: 0.35 },
          { label: 'Aylık Stres (0–10)', data: t.stressM, tension: 0.35, yAxisID: 'y2' }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'top' } },
        scales: {
          y: { min: -1, max: 1, title: { display: true, text: 'Mood' } },
          y2: { position: 'right', min: 0, max: 10, grid: { drawOnChartArea: false }, title: { display: true, text: 'Stres' } }
        }
      }
    });
  }

  (function bindWeeklyReportModal(){
    const el = document.getElementById('modalWeeklyReport');
    if(!el) return;
    const scopeSel = document.getElementById('trendScope');
    const patientSel = document.getElementById('trendPatient');

    const patientOptions = allNames.slice();

    function ensurePatientsInSelect(){
      if(!patientSel) return;
      if(patientSel.querySelectorAll('option').length > 0) return;
      patientOptions.forEach(n=>{
        const opt = document.createElement('option');
        opt.value = n;
        opt.textContent = n;
        patientSel.appendChild(opt);
      });
    }

    function recommendationHtml(scope, name){
      if(scope !== 'patient' || !name){
        return '• Klinik genelinde en yüksek riskli danışan için kısa değerlendirme planla.<br>• Uykusu düşen danışanlarda uyku hijyeni ve ekran süresi kuralını hatırlat.<br>• Orta risk grubunda katılım devamlılığını artırmak için otomatik hatırlatma öner.';
      }
      const p = patientByName(name);
      if(!p) return '• Seçili danışan için öneri bulunamadı.';
      const recs = [];
      if(p.risk === 'Yüksek'){
        recs.push('• Yakın takip ve kısa check-in planla.');
        recs.push('• Uyku bozulması belirgin ise gün sonu rutin ve tetikleyici takibi öner.');
        recs.push('• Kriz hissi artarsa acil destek yönlendirmesini tekrar hatırlat.');
      }else if(p.risk === 'Orta'){
        recs.push('• Haftalık görüşmede stres kaynağını ayrıştır.');
        recs.push('• Düzenli kayıt bırakma ve nefes/yürüyüş rutini hedefi ver.');
        recs.push('• Uyku düşüşü varsa ekran süresi ve yatış saati planı öner.');
      }else if(p.risk === 'Stabil'){
        recs.push('• Mevcut rutini koru, küçük hedeflerle süreklilik sağla.');
        recs.push('• İş/okul yükü artarsa mikro mola ve planlama tekniğini sürdür.');
        recs.push('• Haftalık kaydı aksatmadan eğilim değişimini izle.');
      }else{
        recs.push('• Koruyucu rutinleri devam ettir.');
        recs.push('• İyileşme sinyallerini güçlendirmek için hafif fiziksel aktivite öner.');
        recs.push('• Ani değişim olursa erken bildirim bırakmasını hatırlat.');
      }
      return recs.join('<br>');
    }

    
function update(){
      const scope = scopeSel ? scopeSel.value : 'clinic';
      const name = patientSel ? patientSel.value : '';
      if(scope === 'patient'){
        if(patientSel){
          patientSel.disabled = false;
          if(!patientSel.value) patientSel.value = patientOptions[0];
        }
      }else{
        if(patientSel) patientSel.disabled = true;
      }
      renderWeeklyReportCharts(scope, patientSel ? patientSel.value : '');
      const currentName = patientSel ? patientSel.value : '';
      const recEl = document.getElementById('trendRecommendation');
      if(recEl) recEl.innerHTML = recommendationHtml(scope, currentName);
      const moodEl = document.getElementById('weeklyKpiMood');
      const stressEl = document.getElementById('weeklyKpiStress');
      const partEl2 = document.getElementById('weeklyKpiParticipation');
      if(scope === 'patient' && currentName){
        const pp = patientByName(currentName);
        if(pp){
          if(moodEl) moodEl.textContent = `${Number(pp.mood||0) > 0 ? '+' : ''}${Number(pp.mood||0).toFixed(2)}`;
          if(stressEl) stressEl.textContent = `${Math.round(Number(pp.stress||0))}%`;
          if(partEl2) partEl2.textContent = '1/1';
        }
      } else {
        const src = (listItems || patients || []);
        const avgMood = src.length ? src.reduce((a,b)=>a+Number(b.mood||0),0)/src.length : 0;
        const avgStress = src.length ? src.reduce((a,b)=>a+Number(b.stress||0),0)/src.length : 0;
        const participated = src.filter(p => p.latestRecord && Object.keys(p.latestRecord).length).length;
        if(moodEl) moodEl.textContent = `${avgMood > 0 ? '+' : ''}${avgMood.toFixed(2)}`;
        if(stressEl) stressEl.textContent = `${Math.round(avgStress)}%`;
        if(partEl2) partEl2.textContent = `${participated}/${src.length}`;
      }
    }

    function prime(){
      ensurePatientsInSelect();
      if(scopeSel && !scopeSel.value) scopeSel.value = 'clinic';
      if(patientSel && !patientSel.value) patientSel.value = patientOptions[0];
      update();
    }

    el.addEventListener('show.bs.modal', ()=>{
      if(scopeSel) scopeSel.value = 'clinic';
      if(patientSel) patientSel.value = patientOptions[0];
      prime();
    });
    el.addEventListener('hidden.bs.modal', ()=>{ destroyCharts(); });

    if(scopeSel) scopeSel.addEventListener('change', update);
    if(patientSel) patientSel.addEventListener('change', update);

    // Modal'ı açan butonlara tıklanınca da (event çalışmasa bile) listeyi doldur.
    document.querySelectorAll('[data-bs-target="#modalWeeklyReport"]').forEach(btn=>{
      btn.addEventListener('click', ()=>{
        // modal henüz DOM'a görünür olmadan önce doldurup ardından çizelim
        prime();
        setTimeout(()=>prime(), 50);
      });
    });

    // İlk yüklemede de listeleri hazırla (select boş görünmesin).
    if(document.readyState === 'loading'){
      document.addEventListener('DOMContentLoaded', prime);
    }else{
      prime();
    }
  })();

