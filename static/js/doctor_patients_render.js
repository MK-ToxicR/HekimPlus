function renderEmptyDetail(message){
    patientDetail.innerHTML = `
      <div class="cardx">
        <div class="cardx-body">
          <div class="muted" style="font-weight:900; font-size:12px;">Danışan Özeti</div>
          <div class="mt-2 p-3" style="border:1px solid var(--line); border-radius:18px;">
            <div style="font-weight:900;">Gösterilecek danışan bulunamadı</div>
            <div class="muted" style="font-size:13px;">${message}</div>
          </div>
        </div>
      </div>
    `;
  }

  function renderDetail(p){
    patientDetail.innerHTML = `
      <div class="cardx" style="border-radius:18px; overflow:hidden;">
        <div class="cardx-head d-flex align-items-center justify-content-between">
          <div class="d-flex align-items-center gap-2">
            <div class="avatar">${getInitials(p.name)}</div>
            <div>
              <div style="font-weight:900;">${p.name} (ID: ${p.id})</div>
              <div class="muted" style="font-size:13px;">Son kayıt: ${p.last} • <span style="font-weight:900;">Tema:</span> ${((window.__PATIENT_THEME_MAP__||{})[p.username] || (window.__PATIENT_THEME_MAP__||{})[p.name] || "—")}</div>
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
            <!-- Use Bootstrap's native modal toggle for reliability -->
            <button
              class="btn btn-soft w-100 js-detail"
              type="button"
              data-pid="${p.id}"
              data-bs-toggle="modal"
              data-bs-target="#modalPatientDetail"
              onclick="window.__modalMode='detail'; window.__lastPatientPid='${p.id}'">
              Detay
            </button>
          </div>
        </div>
      </div>
    `;
    renderQuickStressChart(p);
  }

  function renderList(items){
    patientList.innerHTML = "";
    if(!items.length){
      patientList.innerHTML = `<div class="p-3 muted" style="border:1px solid var(--line); border-radius:16px; font-size:13px;">Bu görünüm için danışan bulunamadı.</div>`;
      return;
    }
    items.forEach((p, idx) => {
      const a = document.createElement("button");
      a.type = "button";
      a.className = "list-group-item list-group-item-action d-flex align-items-center justify-content-between";
      const theme = (ptmData[p.username] || ptmData[p.name] || "—");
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

  if(patientSearch){
    patientSearch.addEventListener("input", (e) => {
      const q = (e.target.value || "").toLowerCase().trim();
      const filtered = listItems.filter(p => (p.name + " " + p.id).toLowerCase().includes(q));
      renderList(filtered);
    });
  }

  function refreshSummaryCards(){
    const done = listItems.filter(p => p.latestRecord && Object.keys(p.latestRecord).length).length;
    const total = listItems.length;
    const alertCount = listItems.filter(p => ['Yüksek','Orta'].includes(String(p.risk||''))).length;
    const pct = total ? Math.round((done/total)*100) : 0;
    const kpi = document.getElementById("kpiParticipation");
    document.getElementById("kpiParticipationValue").textContent = `${done}/${total} • %${pct}`;
    const totalKpiEl = document.getElementById("kpiTotalValue");
    if(totalKpiEl) totalKpiEl.textContent = String(total);
    const alertKpiEl = document.getElementById("kpiAlertValue");
    if(alertKpiEl) alertKpiEl.textContent = String(alertCount);

    const durations = listItems
      .map(p => {
        const note = String(p.note || '');
        return note ? Math.max(4, Math.min(20, Math.round(note.length / 18))) : 0;
      })
      .filter(v => v > 0);
    const avgDuration = durations.length ? Math.round(durations.reduce((a, b) => a + b, 0) / durations.length) : 0;
    const durationKpiEl = document.getElementById("kpiDurationValue");
    if(durationKpiEl) durationKpiEl.textContent = `${avgDuration} sn`;

    const recommendationEl = document.getElementById("clinicRecommendationText");
    if(recommendationEl){
      if(!total) recommendationEl.textContent = "Henüz onaylı danışan yok; yeni kayıtlar geldikçe özet burada görünür.";
      else if(alertCount > 0) recommendationEl.textContent = `${alertCount} danışan için yakın takip sinyali var; uyarılar modalından önceliklendirme yapılabilir.`;
      else if(done < total) recommendationEl.textContent = `${total - done} danışan bu hafta kayıt bırakmadı; hatırlatma akışı önerilir.`;
      else recommendationEl.textContent = "Kayıt akışı güncel görünüyor; haftalık trend görünümünden değişimi takip edebilirsiniz.";
    }

    if(done === total && total > 0){
      kpi.classList.remove("danger");
      kpi.classList.add("okay");
    }else{
      kpi.classList.remove("okay");
      kpi.classList.add("danger");
    }
  }

  // Backward-compatible helper (some older inline handlers may still call this)
  window.__openPatientDetailById = function(pid){
    try{
      window.__modalMode = 'detail';
      window.__lastPatientPid = pid;
      const p = (listItems || patients || []).find(x=>x.id===pid);
      if(p){
        openDetailModal(p);
        new bootstrap.Modal(document.getElementById('modalPatientDetail')).show();
      }
    }catch(e){}
  };

	function openDetailModal(p){
    window.__CURRENT_PATIENT__ = p;
    const theme = ((window.__PATIENT_THEME_MAP__||{})[p.username] || (window.__PATIENT_THEME_MAP__||{})[p.name] || "—");
    document.getElementById("mpdTitle").textContent = p.name + " • Detay";
    document.getElementById("mpdSub").textContent = p.id + " • Tema: " + theme + " • Son kayıt: " + p.last;
    const h = normalizeHistorySnapshot(p.name, p);
    const riskReasons = buildRiskReasons(p, h);
    const aiRecs = buildAIRecommendations(p, h);
    // Summary form (level + item strings) for the Detail modal
    const ew = buildEarlyWarningsSummary(p, h);
    document.getElementById("mpdBody").innerHTML = `
      <div class="row g-2">
        <div class="col-12 col-md-4"><div class="kpi"><div class="label">Mood</div><div class="value">${p.mood > 0 ? "+" : ""}${p.mood.toFixed(2)}</div><div class="muted" style="font-size:12px; font-weight:800;">Skor</div></div></div>
        <div class="col-12 col-md-4"><div class="kpi"><div class="label">Stres</div><div class="value">${p.stress}%</div><div class="muted" style="font-size:12px; font-weight:800;">Skor</div></div></div>
        <div class="col-12 col-md-4"><div class="kpi"><div class="label">Uyku</div><div class="value">${p.sleep}</div><div class="muted" style="font-size:12px; font-weight:800;">Durum</div></div></div>
      </div>
      <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;">
        <div class="muted" style="font-weight:900; font-size:12px;">Özet</div>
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
        <div class="muted" style="font-weight:900; font-size:12px;">Risk Gerekçeleri</div>
        <div class="mt-2">${riskReasons.map(r=>`<span class="badgex warn me-1 mb-1">${r}</span>`).join('')}</div>
        <div class="muted mt-2" style="font-size:12px;">Not: Bu çıkarımlar destek amaçlıdır; tanı/teşhis değildir.</div>
      </div>
      <div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px; background: rgba(20,200,120,0.06);">
        <div class="muted" style="font-weight:900; font-size:12px;">Yapay Zeka Önerileri</div>
        <div class="mt-2" style="display:grid; gap:6px;">
          ${aiRecs.map(s=>`<div style="font-weight:900;">• ${s}</div>`).join('')}
        </div>
        <div class="muted mt-2" style="font-size:12px;">Kaynak: Metin sinyalleri + self-report + trend. Hekim kararını destekler.</div>
      </div>
      <div class="mt-3 d-grid" style="gap:10px;">
        <button class="btn btn-soft js-open-history" type="button" data-name="${p.name}">📜 Günlük Kayıt Geçmişi</button>
      </div>
    `;
    // NOTE: do not force .show() here; in normal flow the button toggles the modal.
  }

  // When the detail modal is opened via Bootstrap toggle, populate it reliably.
  (function bindDetailModalPopulate(){
    const el = document.getElementById('modalPatientDetail');
    if(!el) return;
    el.addEventListener('show.bs.modal', (ev)=>{
      try{
        // Prefer the triggering button's pid, fall back to the last pid.
        const trigger = ev && ev.relatedTarget ? ev.relatedTarget : null;
        const pid = (trigger && trigger.getAttribute && trigger.getAttribute('data-pid')) || window.__lastPatientPid;
        if(!pid) return;
        const p = (listItems || patients || []).find(x=>x.id===pid);
        if(p) openDetailModal(p);
        else document.getElementById('mpdBody').innerHTML = '<div class="muted" style="font-weight:900;">Danışan detayı bulunamadı.</div>';
      }catch(e){
        try{ document.getElementById('mpdBody').innerHTML = '<div class="muted" style="font-weight:900;">Detay kartı hazırlanamadı.</div>'; }catch(_){ }
      }
    });
  })();

  const dailyHistories = {};

  // --- Early warning & risk explanations helpers ---
  function buildRiskReasons(p, h){
    const out = [];
    if(p.badge === 'warn' || (p.risk||'').toLowerCase().includes('yüksek')) out.push('Yüksek risk rozeti');
    if(Number(p.stress) >= 70) out.push('Stres skoru: ' + p.stress + '%');
    if((p.sleep||'').toLowerCase().includes('çok') || (p.sleep||'').toLowerCase().includes('düşük') || (p.sleep||'').toLowerCase().includes('köt')) out.push('Uyku sinyali: ' + p.sleep);
    if(typeof p.mood === 'number' && p.mood < -0.35) out.push('Duygu durumu eğilimi negatif');
    if(h && h.stress !== undefined) out.push('Self-report stres: ' + h.stress + '/10');
    if(h && h.mood) out.push('Self-report duygu: ' + h.mood);
    if(h && h.sleep) out.push('Self-report uyku: ' + h.sleep);
    if(h && (h.text||'').match(/kayg|panik|uykusuz|nefes|sıkış|umutsuz|öldür|intihar|kesmek|depres/i)) out.push('Metin sinyali: kritik/yoğun olumsuz içerik');
    const kp = (h && h.analysis && h.analysis.key_phrases_payload) || p.backendReasons || null;
    if(kp){
      const highs = kp.matched_high_keywords || [];
      const meds = kp.matched_medium_keywords || [];
      if(highs.length) out.push('Kritik anahtar ifade: ' + highs.slice(0,2).join(', '));
      if(meds.length) out.push('Destekleyici risk ifadesi: ' + meds.slice(0,2).join(', '));
    }
    if(p.latestAnalysis && p.latestAnalysis.risk_score){ out.push('Risk skoru: ' + p.latestAnalysis.risk_score); }
    if(out.length === 0) out.push('Stabil; belirgin risk sinyali yok');
    return [...new Set(out)];
  }

  // AI recommendations shown in the Detail modal.
  // Goal: "iyiye yönelik" ve mevcut sinyallerle uyumlu, kısa ve aksiyon alınabilir öneriler üretmek.
  function buildAIRecommendations(p, h){
    const recs = [];
    const stress10 = h && typeof h.stress === 'number' ? h.stress : null;
    const sleep = (h && h.sleep) ? String(h.sleep).toLowerCase() : String(p.sleep||'').toLowerCase();
    const moodSelf = (h && h.mood) ? String(h.mood).toLowerCase() : '';
    const text = (h && h.voice) ? String(h.voice) : '';

    // 1) Risk / stres odaklı
    if((text && /öldür|intihar|kesmek|kendime zarar/i.test(text)) || (p.latestAnalysis && String(p.latestAnalysis.risk_level||'').toUpperCase()==='HIGH')){
      recs.push('Acil risk dili görüldüğü için güvenlik değerlendirmesi ve aynı gün kısa check-in planla.');
      recs.push('Yakın destek kişisi, ortam güvenliği ve kriz protokolü adımlarını netleştir.');
    } else if(Number(p.stress) >= 75 || (stress10 !== null && stress10 >= 7)){
      recs.push('Kısa süreli "zeminleme" + 4-7-8 nefes (2–3 tur) öner; tetikleyiciyi (iş/uyku/ilişki) netleştir.');
      recs.push('Bir sonraki seansta: "tetikleyici → beden tepkisi → düşünce" zincirini birlikte çıkarıp mikro müdahale planı oluştur.');
    }

    // 2) Uyku sinyali
    if(sleep.includes('köt') || sleep.includes('düş') || sleep.includes('çok')){
      recs.push('Uyku hijyeni mini planı: yatmadan 60 dk ekran kapat, kafein kesme saati belirle, aynı saat rutini.');
      recs.push('Gece uyanmaları için: 10 dk gevşeme + not defteri (zihin boşaltma) öner.');
    }

    // 3) Duygu durumu
    if(moodSelf.includes('üzg') || text.match(/umutsuz|keyifsiz|isteksiz/i)){
      recs.push('Duygu düzenleme için: gün içinde 1 küçük "keyif/başarma" aktivitesi planla (5–10 dk).');
      recs.push('Sosyal destek: güvenli bir kişiyle kısa görüşme/mesajlaşma hedefi koy.');
    }
    if(moodSelf.includes('gerg') || text.match(/kayg|panik|sıkış/i)){
      recs.push('Kaygı anında: 5-4-3-2-1 duyusal egzersizi + kısa yürüyüş (5 dk) öner.');
    }

    // 4) Genel koruyucu öneriler (her profil)
    const themes = Array.isArray(p.themes) ? p.themes.map(x=>String(x).toLowerCase()) : [];
    if(themes.some(t=>t.includes('rutin') || t.includes('denge'))){
      recs.push('Rutin korunuyorsa: haftalık 1 hedefi ölçülebilir hale getir ("3 gün 10 dk yürüyüş" gibi).');
    }else{
      recs.push('Takip kolaylığı için: 2 soruluk mikro check-in (stres 0–10, uyku iyi/orta/kötü) standartlaştır.');
    }

    // 5) Güvenlik / sınır
    recs.push('Not: Sistem yalnızca destek amaçlıdır; acil risk şüphesinde klinik protokole göre değerlendirme planla.');

    // de-dup + limit
    return [...new Set(recs)].slice(0, 6);
  }

  // Detailed pairs (k/v) used in the Session Preparation modal
  function buildEarlyWarningPairs(p, h){
    const warn = [];
    if(h && typeof h.stress === 'number' && h.stress >= 8) warn.push({k:'yüksek stres (self-report)', v: h.stress + '/10'});
    if(h && (String(h.sleep||'').toLowerCase().includes('köt') || String(h.sleep||'').toLowerCase().includes('düş'))) warn.push({k:'uyku bozulması (self-report)', v:String(h.sleep)});
    if((p.sleep||'').toLowerCase().includes('çok düşük') || (p.sleep||'').toLowerCase().includes('köt') || (p.sleep||'').toLowerCase().includes('düş')) warn.push({k:'uyku', v:p.sleep});
    if(Number(p.stress) >= 80) warn.push({k:'stres (model)', v:p.stress + '%'});
    if(typeof p.mood === 'number' && p.mood < -0.35) warn.push({k:'duygu trendi', v:'negatif'});
    if(h && (h.text||'').match(/öldür|intihar|kesmek|kendime zarar/i)) warn.push({k:'kriz dili', v:'kritik ifade tespit edildi'});
    if(p.latestAnalysis && String(p.latestAnalysis.risk_level||'').toUpperCase()==='HIGH') warn.push({k:'analiz', v:'yüksek risk'});
    if(warn.length === 0) warn.push({k:'erken uyarı', v:'yok'});
    return [...new Map(warn.map(x=>[x.k+':'+x.v,x])).values()];
  }

  // Compact summary (level + list of human strings) used in the Detail modal
  function buildEarlyWarningsSummary(p, h){
    const pairs = buildEarlyWarningPairs(p, h);
    const severe = pairs.some(x => String(x.v).match(/9\/10|8\/10|kötü|çok düşük|%8\d|%9\d/i));
    const items = pairs.map(x => `${x.k}: ${x.v}`);
    return {
      levelClass: severe ? 'warn' : 'ok',
      levelText: severe ? 'Yüksek' : 'Stabil',
      items
    };
  }

  function openSessionPrep(){
    const p = window.__CURRENT_PATIENT__;
    if(!p) return;
    const h = normalizeHistorySnapshot(p.name, p);
    document.getElementById('mspTitle').textContent = p.name + ' • Seans Hazırlığı';

    const reasons = buildRiskReasons(p, h);
    const warnings = buildEarlyWarningPairs(p, h);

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
          <div class="muted" style="font-size:13px;">Bu ekran tanı/teşhis koymaz; karar hekimindir.</div>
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
          <div style="font-weight:1000;">Seans Notu</div>
          <textarea class="form-control" rows="3" style="border-radius:14px;" placeholder="Risk gerekçesi / hedef / izlenecek plan..."></textarea>
          <div class="muted mt-2" style="font-size:12px;">Notlar bu tarayıcı oturumunda yerel tutulur.</div>
        </div>
      </div>
    `;
    document.getElementById('mspBody').innerHTML = body;
    bootstrap.Modal.getOrCreateInstance(document.getElementById('modalSessionPrep')).show();
  }

  function markSessionPlanned(){
    // Sadece UI geri bildirimi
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
    if(!h) return `<div class="muted" style="font-weight:900;">Bu danışan için kayıt bulunamadı.</div>`;
    const entries = Array.isArray(h.entries) ? h.entries : [h];
    return entries.map(entry=>{
      const qaHtml = (entry.qa||[]).map(([k,v])=>`<div class="d-flex justify-content-between" style="border:1px solid var(--line); border-radius:14px; padding:8px 10px;"><div style="font-weight:900;">${k}</div><div class="muted" style="font-weight:900;">${v}</div></div>`).join('');
      const audioHtml = entry.audio_url ? `<a class="btn btn-soft btn-sm mt-2" href="${escapeHtml(entry.audio_url)}" target="_blank" rel="noopener">Ses kaydını aç</a>` : '';
      return `
        <div style="border:1px solid var(--line); border-radius:18px; padding:14px; margin-bottom:12px; background: rgba(14,90,167,0.03);">
          <div class="chat-date" style="margin-top:0;">${entry.date || entry.created_at_iso || 'Kayıt'}</div>
          <div class="chat-body" style="min-height:auto; padding:0; background:transparent; box-shadow:none;">
            <div class="msg-row right"><div class="bubble outgoing">🎙️ Ses Kaydı (metin): ${entry.voice || entry.record_text || ''}</div></div>
            <div class="msg-row left"><div class="bubble incoming">Kayıdını aldım. Teşekkür ederim. İstersen bugün 0–10 arası stres seviyeni yaz.</div></div>
            <div class="msg-row right"><div class="bubble outgoing">Stres: ${entry.stress}/10</div></div>
            <div class="msg-row left"><div class="bubble incoming">Teşekkürler ✅ Şimdi tek kelimeyle bugün duygu durumun? (mutlu / normal / gergin / üzgün)</div></div>
            <div class="msg-row right"><div class="bubble outgoing">Duygu durumu: ${entry.mood}</div></div>
            <div class="msg-row left"><div class="bubble incoming">Anladım. Uykun nasıldı? (iyi / orta / kötü)</div></div>
            <div class="msg-row right"><div class="bubble outgoing">Uyku: ${entry.sleep}</div></div>
          </div>
          ${audioHtml}
          <div class="mt-3" style="display:grid; gap:8px;">${qaHtml}</div>
        </div>
      `;
    }).join('');
  }

  async function openHistoryModal(name){
    const historyModalEl = document.getElementById('modalPatientDetail');
    document.getElementById('mpdTitle').textContent = name + ' • Günlük Kayıt Geçmişi';
    document.getElementById('mpdSub').textContent = 'Mevcut risk / duygu durumu ile uyumlu günlük kayıtlar';
    document.getElementById('mpdBody').innerHTML = '<div class="muted" style="font-weight:900;">Kayıt geçmişi hazırlanıyor...</div>';
    const backendItems = await fetchBackendHistory(patientByName(name));
    if(backendItems && backendItems.length){
      dailyHistories[name] = {entries: backendItems.map(it => ({
        date: it.created_at_iso || 'Kayıt',
        audio_url: it.audio_url || it.audio_uri || '',
        voice: it.record_text || '',
        record_text: it.record_text || '',
        stress: it.stress || 0,
        mood: it.mood || 'normal',
        sleep: it.sleep || 'orta',
        analysis: { risk_level: it.risk_level || 'LOW', risk_score: it.risk_score || 0, emotion_label: it.emotion_label || 'neutral' },
        qa: [
          ['Risk', `${it.risk_level || 'LOW'} • ${it.risk_score || 0}`],
          ['Duygu etiketi', it.emotion_label || 'neutral'],
          ['AI etiket', it.ai_sentiment_label || '—'],
          ['AI güven', String(it.ai_sentiment_confidence ?? 0)]
        ]
      }))};
    }
    document.getElementById('mpdBody').innerHTML = renderHistoryHtml(name);
    const openEls = Array.from(document.querySelectorAll('.modal.show')).filter(m => m.id !== 'modalPatientDetail');
    if(openEls.length){
      const first = openEls[0];
      bootstrap.Modal.getOrCreateInstance(first).hide();
      first.addEventListener('hidden.bs.modal', ()=>{ bootstrap.Modal.getOrCreateInstance(historyModalEl).show(); }, {once:true});
      return;
    }
    bootstrap.Modal.getOrCreateInstance(historyModalEl).show();
  }

  document.addEventListener('click', (e)=>{
    const btn = e.target.closest('.js-open-history');
    if(!btn) return;
    const name = btn.getAttribute('data-name');
    window.__modalMode = 'history';
    void openHistoryModal(name);
  });

  // KPI modal data
function pill(text, cls="ok"){
    return `<span class="badgex ${cls}" style="border-radius:999px;">${text}</span>`;
  }
  
