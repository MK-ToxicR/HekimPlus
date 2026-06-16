  document.addEventListener('click', (e)=>{
    const btn = e.target.closest('.js-filter');
    if(!btn) return;
    const mode = btn.getAttribute('data-filter');
    let items = listItems.slice();
    if(mode === 'high') items = items.filter(p => p.risk === 'Yüksek' || p.risk === 'Orta');
    else if(mode === 'stable') items = items.filter(p => p.risk === 'Düşük' || p.risk === 'Stabil');
    else if(mode === 'participated') items = items.filter(p => p.latestRecord && Object.keys(p.latestRecord).length);
    renderList(items);
    if(items[0]) renderDetail(items[0]);
    else renderEmptyDetail('Bu filtreyle eşleşen danışan bulunamadı.');
    const modalEl = document.getElementById('modalFilter');
    const inst = modalEl ? bootstrap.Modal.getInstance(modalEl) : null;
    if(inst) inst.hide();
  });


  async function hydrateBackendPatients(){
    try{
      const data = await fetchJsonWithTimeout('/api/backend/doctor/patients/');
      if(!data || !data.ok || !Array.isArray(data.items)) return;
      const byKey = new Map(data.items.map(x => [x.username || x.patient_key || x.full_name, x]));
      for(let i=0;i<listItems.length;i++){
        const key = listItems[i].patient_key || listItems[i].username || listItems[i].name;
        const row = byKey.get(key) || byKey.get(listItems[i].name);
        if(!row) continue;
        const rec = row.latest_record || {};
        const an = row.latest_analysis || {};
        const merged = { ...listItems[i], patient_key: listItems[i].patient_key || listItems[i].username || row?.username || '' };
        merged.latestRecord = rec;
        merged.latestAnalysis = an;
        if(Object.keys(rec).length){
          merged.last = rec.created_at_iso ? rec.created_at_iso.slice(11,16) : 'Az önce';
          const recStress = Number(rec.stress);
          merged.stress = Number.isFinite(recStress) ? recStress * 10 : Number(merged.stress || 0);
          merged.sleep = rec.sleep || merged.sleep;
          merged.note = rec.transcript_text || merged.note;
          merged.self_report = {
            stress_0_10: rec.stress ?? merged.self_report?.stress_0_10 ?? 0,
            mood: rec.mood || merged.self_report?.mood || 'normal',
            sleep: rec.sleep || merged.self_report?.sleep || 'orta',
            note: rec.transcript_text || merged.self_report?.note || '',
          };
        }
        if(Object.keys(an).length){
          merged.risk = riskLabelTr(an.risk_level || merged.risk);
          merged.badge = riskBadgeFromLevel(an.risk_level || merged.badge);
          merged.mood = moodScoreFromLabel(an.emotion_label || '', merged.mood);
          merged.backendRiskScore = an.risk_score || 0;
          merged.backendReasons = an.key_phrases_payload || null;
        }
        listItems[i] = merged;
        const hist = await fetchBackendHistory(merged);
        if(hist && hist.length){
	          dailyHistories[merged.name] = {entries: hist.map(it => ({
	            date: it.created_at_iso || 'Kayıt',
	            audio_url: it.audio_url || it.audio_uri || '',
	            voice: it.record_text || '',
            record_text: it.record_text || '',
            stress: Number.isFinite(Number(it.stress)) ? Number(it.stress) : 0,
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
      }
    }catch(_){ }
  }

  function safeFillKpiModals(){
    try{ fillKpiModals(); }catch(_){ }
  }

  function initialRender(){
    renderList(listItems);
    const qs2 = new URLSearchParams(window.location.search);
    const selectedByQuery = qs2.get('patient_name');
    const selectedPatient = listItems.find(x => x.name === selectedByQuery) || listItems[0];
    if(selectedPatient) renderDetail((listItems || []).find(x => x.name === (selectedByQuery||'')) || selectedPatient);
    else renderEmptyDetail('Bu hekim hesabına bağlı danışan bulunmuyor.');
    refreshSummaryCards();
    safeFillKpiModals();
  }

  // init: always render immediately so the hekim panel is usable even if backend APIs are slow.
  initialRender();
  hydrateBackendPatients().finally(()=>{
    const currentName = window.__CURRENT_PATIENT__?.name;
    renderList(listItems);
    const selectedPatient = listItems.find(x => x.name === currentName) || listItems[0];
    if(selectedPatient) renderDetail(selectedPatient);
    else renderEmptyDetail('Bu hekim hesabına bağlı danışan bulunmuyor.');
    refreshSummaryCards();
    safeFillKpiModals();
  });
