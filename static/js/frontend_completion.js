/* Hekim+ frontend completion layer
   Scope: UI-only behaviours. Does not alter backend/AI contracts. */
(function(){
  'use strict';

  const LS = 'hekimplus.ui.';
  const $ = (sel, root=document) => root.querySelector(sel);
  const $$ = (sel, root=document) => Array.from(root.querySelectorAll(sel));

  function esc(s){
    return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }
  function setPref(k,v){ try{ localStorage.setItem(LS+k, JSON.stringify(v)); }catch(_){} }
  function getPref(k, fallback){ try{ const v=localStorage.getItem(LS+k); return v==null ? fallback : JSON.parse(v); }catch(_){ return fallback; } }

  function ensureModal(){
    let el = $('#frontendActionModal');
    if(el) return el;
    const wrap = document.createElement('div');
    wrap.innerHTML = `
      <div class="modal fade" id="frontendActionModal" tabindex="-1" aria-hidden="true">
        <div class="modal-dialog modal-dialog-centered modal-lg">
          <div class="modal-content" style="border-radius:22px; overflow:hidden;">
            <div class="modal-header">
              <div>
                <h5 class="modal-title" id="frontendActionTitle" style="font-weight:900;">İşlem</h5>
                <div class="muted" id="frontendActionSub" style="font-size:13px;">Hekim+ arayüz işlemi</div>
              </div>
              <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
            </div>
            <div class="modal-body" id="frontendActionBody"></div>
            <div class="modal-footer" id="frontendActionFooter">
              <button class="btn btn-soft" type="button" data-bs-dismiss="modal">Kapat</button>
            </div>
          </div>
        </div>
      </div>`;
    document.body.appendChild(wrap.firstElementChild);
    return $('#frontendActionModal');
  }

  function showModal(title, body, opts={}){
    const el = ensureModal();
    $('#frontendActionTitle').textContent = title;
    $('#frontendActionSub').textContent = opts.sub || 'Hekim+ frontend işlemi';
    $('#frontendActionBody').innerHTML = body;
    $('#frontendActionFooter').innerHTML = opts.footer || '<button class="btn btn-soft" type="button" data-bs-dismiss="modal">Kapat</button>';
    bootstrap.Modal.getOrCreateInstance(el).show();
  }

  function toast(msg, kind='ok'){
    let box = $('#uiToastBox');
    if(!box){
      box = document.createElement('div');
      box.id = 'uiToastBox';
      box.style.cssText = 'position:fixed; right:18px; bottom:18px; z-index:20000; display:grid; gap:10px; max-width:min(420px, calc(100vw - 36px));';
      document.body.appendChild(box);
    }
    const item = document.createElement('div');
    item.className = 'cardx';
    item.style.cssText = 'border-radius:18px; padding:12px 14px; box-shadow:0 18px 40px rgba(15,23,42,.16);';
    item.innerHTML = `<div style="font-weight:1000;">${kind==='ok'?'✅':'ℹ️'} ${esc(msg)}</div>`;
    box.appendChild(item);
    setTimeout(()=>{ item.style.opacity='0'; item.style.transform='translateY(8px)'; item.style.transition='all .25s ease'; }, 2200);
    setTimeout(()=> item.remove(), 2600);
  }

  function checked(name, def=false){ return getPref(name, def) ? 'checked' : ''; }
  function switchRow(key, label, help, def=false){
    return `<div class="d-flex align-items-start justify-content-between gap-3 p-3" style="border:1px solid var(--line); border-radius:18px;">
      <div><div style="font-weight:900;">${esc(label)}</div><div class="muted" style="font-size:13px;">${esc(help)}</div></div>
      <div class="form-check form-switch"><input class="form-check-input js-ui-pref" type="checkbox" role="switch" data-pref="${esc(key)}" ${checked(key, def)}></div>
    </div>`;
  }

  function actionFromButton(btn){
    const explicit = btn.getAttribute('data-ui-action');
    if(explicit) return explicit;
    const text = (btn.textContent || '').trim().toLocaleLowerCase('tr-TR');
    const title = (btn.getAttribute('title') || '').trim().toLocaleLowerCase('tr-TR');
    const href = (btn.getAttribute('href') || '').trim();
    if(href === '#' && text.includes('randevu')) return 'appointment-info';
    if(text === 'dosyalar') return 'chat-files';
    if(title.includes('ayar')) return 'chat-settings';
    if(text.includes('şifremi unuttum')) return 'forgot-password';
    if(text.includes('şifre değiştir')) return 'change-password';
    if(text.includes('oturum cihaz')) return 'sessions';
    if(text.includes('2fa')) return 'twofa';
    if(text.includes('profilimi gizle')) return 'privacy-profile';
    if(text.includes('veri paylaş')) return 'privacy-share';
    if(text.includes('randevu bildirimi')) return 'notify-appointment';
    if(text.includes('mesaj bildirimi')) return 'notify-message';
    if(text === 'türkçe') return 'lang-tr';
    if(text === 'english') return 'lang-en';
    if(text.includes('aktif oturum')) return 'security-sessions';
    if(text.includes('cihaz geçmiş')) return 'security-devices';
    if(text.includes('yazıyı büyüt')) return 'access-font';
    if(text.includes('yüksek kontrast')) return 'access-contrast';
    if(text.includes('çalışma saat')) return 'clinic-hours';
    if(text.includes('uyarı eşik')) return 'risk-thresholds';
    if(text.includes('entegrasyon')) return 'integrations';
    if(text.includes('pdf çıktı')) return 'export-print';
    if(text === 'kaydet') return btn.closest('#modalClinicSettings') ? 'clinic-save' : '';
    if(text === 'sss') return 'faq';
    if(text.includes('destek talebi')) return 'support-ticket';
    return '';
  }

  function renderAction(action, btn){
    switch(action){
      case 'privacy-profile':
        return showModal('Profil Görünürlüğü', `${switchRow('profile.hidden','Profilimi gizle','Profil adınız dış listelerde maskeli gösterilir; hekim/danışan eşleşmesi korunur.', false)}<div class="mt-3 muted" style="font-size:13px;">Bu tercih tarayıcıda saklanır ve demo arayüzünde anında görünürlük davranışını temsil eder.</div>`, {sub:'Gizlilik tercihi'});
      case 'privacy-share':
        return showModal('Veri Paylaşımı', `${switchRow('data.share.analytics','Anonim kullanım metriği','Kişisel veri içermeyen ekran kullanım metriklerine izin verir.', true)}${switchRow('data.share.ai','AI analizine gönderim','Günlük kayıt metninin kimliksiz analiz pipeline’ına gidebilmesini temsil eder.', true)}<div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;"><b>KVKK notu:</b> Açık rıza geri alma işlemi backend API’si üzerinden ayrıca yapılır.</div>`, {sub:'KVKK uyumlu frontend tercihi'});
      case 'notify-appointment':
        return showModal('Randevu Bildirimleri', `${switchRow('notify.appointment.sms','SMS bildirimi','Randevu saatinden önce SMS hatırlatma gösterimi.', true)}${switchRow('notify.appointment.inapp','Uygulama içi bildirim','Sağ üst bildirim menüsünde randevu uyarısı gösterimi.', true)}<div class="mt-3"><label class="muted" style="font-weight:900; font-size:12px;">Hatırlatma zamanı</label><select class="form-select js-ui-select" data-pref="notify.appointment.before"><option value="30">30 dk önce</option><option value="60">1 saat önce</option><option value="1440">1 gün önce</option></select></div>`, {sub:'Bildirim ayarı'});
      case 'notify-message':
        return showModal('Mesaj Bildirimleri', `${switchRow('notify.message.inapp','Yeni mesaj bildirimi','Hekim/danışan mesajlarında bildirim rozeti üretir.', true)}${switchRow('notify.message.sound','Sessiz olmayan uyarı','Erişilebilirlik için kısa sesli uyarı tercihini temsil eder.', false)}`, {sub:'Mesajlaşma tercihi'});
      case 'lang-tr': setPref('language','tr'); document.documentElement.lang='tr'; return toast('Arayüz dili Türkçe olarak işaretlendi.');
      case 'lang-en': setPref('language','en'); return showModal('Language Preference', '<div class="muted" style="font-size:13px;">English preference was saved for the demo UI. The current graduation-project content remains Turkish because templates are authored in Turkish.</div>', {sub:'Demo language preference'});
      case 'security-sessions':
      case 'sessions':
        return showModal('Aktif Oturumlar', `<div class="p-3" style="border:1px solid var(--line); border-radius:18px;"><div style="font-weight:1000;">Bu cihaz</div><div class="muted" style="font-size:13px;">${esc(navigator.platform || 'Tarayıcı')} • ${new Date().toLocaleString('tr-TR')}</div><span class="badgex ok mt-2">Aktif</span></div><div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;"><div style="font-weight:900;">Güvenlik davranışı</div><div class="muted" style="font-size:13px;">Gerçek oturum sonlandırma backend logout ile yapılır. Bu panel savunmada cihaz/oturum görünürlüğünü tamamlar.</div></div>`, {sub:'Oturum güvenliği'});
      case 'security-devices':
        return showModal('Cihaz Geçmişi', `<div style="display:grid; gap:10px;">${['Chrome / Windows','Mobil tarayıcı','Klinik kiosk'].map((x,i)=>`<div class="d-flex justify-content-between p-3" style="border:1px solid var(--line); border-radius:18px;"><div><b>${x}</b><div class="muted" style="font-size:13px;">${i===0?'Şu anki oturum':'Örnek cihaz kaydı'}</div></div><span class="badgex ${i===0?'ok':'warn'}">${i===0?'Aktif':'Demo'}</span></div>`).join('')}</div>`, {sub:'Cihaz listesi'});
      case 'access-font':
        document.body.classList.toggle('ui-large-font');
        setPref('access.largeFont', document.body.classList.contains('ui-large-font'));
        return toast(document.body.classList.contains('ui-large-font') ? 'Yazı boyutu büyütüldü.' : 'Yazı boyutu normale alındı.');
      case 'access-contrast':
        document.body.classList.toggle('ui-high-contrast');
        setPref('access.highContrast', document.body.classList.contains('ui-high-contrast'));
        return toast(document.body.classList.contains('ui-high-contrast') ? 'Yüksek kontrast açıldı.' : 'Yüksek kontrast kapatıldı.');
      case 'clinic-hours':
        return showModal('Çalışma Saatleri', `<div class="row g-2"><div class="col-md-6"><label class="muted" style="font-weight:900;font-size:12px;">Başlangıç</label><input class="form-control js-ui-input" data-pref="clinic.start" type="time" value="${esc(getPref('clinic.start','09:00'))}"></div><div class="col-md-6"><label class="muted" style="font-weight:900;font-size:12px;">Bitiş</label><input class="form-control js-ui-input" data-pref="clinic.end" type="time" value="${esc(getPref('clinic.end','18:00'))}"></div><div class="col-md-6"><label class="muted" style="font-weight:900;font-size:12px;">Seans süresi</label><select class="form-select js-ui-select" data-pref="clinic.session"><option value="30">30 dk</option><option value="45">45 dk</option><option value="60">60 dk</option></select></div><div class="col-md-6"><label class="muted" style="font-weight:900;font-size:12px;">Çalışma günleri</label><input class="form-control js-ui-input" data-pref="clinic.days" value="${esc(getPref('clinic.days','Pazartesi-Cuma'))}"></div></div>`, {sub:'Klinik profili', footer:'<button class="btn btn-soft" data-bs-dismiss="modal">Kapat</button><button class="btn btn-grad" type="button" data-ui-save-modal>Kaydet</button>'});
      case 'risk-thresholds':
        return showModal('Uyarı Eşikleri', `<div class="row g-2"><div class="col-md-4"><label class="muted" style="font-weight:900;font-size:12px;">Orta risk başlangıcı</label><input class="form-control js-ui-input" data-pref="risk.medium" type="number" min="0" max="100" value="${esc(getPref('risk.medium',55))}"></div><div class="col-md-4"><label class="muted" style="font-weight:900;font-size:12px;">Yüksek risk başlangıcı</label><input class="form-control js-ui-input" data-pref="risk.high" type="number" min="0" max="100" value="${esc(getPref('risk.high',75))}"></div><div class="col-md-4"><label class="muted" style="font-weight:900;font-size:12px;">Stres uyarısı</label><input class="form-control js-ui-input" data-pref="risk.stress" type="number" min="0" max="10" value="${esc(getPref('risk.stress',8))}"></div></div><div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;"><b>Kural:</b> Bu değerler yalnız UI eşiği olarak saklanır; backend/AI risk kararını değiştirmez.</div>`, {sub:'Frontend görünür eşikler', footer:'<button class="btn btn-soft" data-bs-dismiss="modal">Kapat</button><button class="btn btn-grad" type="button" data-ui-save-modal>Kaydet</button>'});
      case 'integrations':
        return showModal('Entegrasyonlar', `<div style="display:grid; gap:10px;">${[
          ['STT Servisi','Ses → metin pipeline durum göstergesi','Aktif'],
          ['Duygu Analizi','Sentiment adapter bağlantı göstergesi','Bağlı'],
          ['Bildirim Servisi','In-app/SMS/e-posta kanal vitrini','Demo'],
          ['Takvim','Randevu bilgisi frontend kartı','Hazır']
        ].map(x=>`<div class="d-flex align-items-start justify-content-between p-3" style="border:1px solid var(--line); border-radius:18px;"><div><b>${x[0]}</b><div class="muted" style="font-size:13px;">${x[1]}</div></div><span class="badgex ${x[2]==='Demo'?'warn':'ok'}">${x[2]}</span></div>`).join('')}</div>`, {sub:'Bağlantı görünürlüğü'});
      case 'clinic-save':
        ['swRem','swSMS','swMask','swExport'].forEach(id=>{ const el=$('#'+id); if(el) setPref('clinic.'+id, !!el.checked); });
        return toast('Klinik ayarları frontend tercihi olarak kaydedildi.');
      case 'export-print':
        toast('PDF çıktısı için yazdırma penceresi açılıyor.');
        setTimeout(()=>window.print(), 200);
        return;
      case 'faq':
        if(window.__openModal) return window.__openModal('liveSupportModal');
        return showModal('SSS', '<div class="muted">Canlı destek modülü yüklenemedi; lütfen footer İletişim bağlantısını kullanın.</div>');
      case 'support-ticket':
        return showModal('Destek Talebi', `<label class="muted" style="font-weight:900;font-size:12px;">Konu</label><input class="form-control mb-2 js-ui-input" data-pref="support.subject" placeholder="Örn. giriş sorunu"><label class="muted" style="font-weight:900;font-size:12px;">Açıklama</label><textarea class="form-control js-ui-input" data-pref="support.body" rows="4" placeholder="Sorunu kısa yazın..."></textarea>`, {sub:'Frontend destek formu', footer:'<button class="btn btn-soft" data-bs-dismiss="modal">Kapat</button><button class="btn btn-grad" type="button" data-ui-save-modal>Talebi Kaydet</button>'});
      case 'forgot-password':
        return showModal('Şifremi Unuttum', '<div class="p-3" style="border:1px solid var(--line); border-radius:18px;"><div style="font-weight:1000;">Hesap doğrulama akışı</div><div class="muted" style="font-size:13px;">Güvenlik için telefon/e-posta doğrulaması sonrası şifre yenileme yapılır. Demo arayüzünde bu ekran destek talebi oluşturma ve giriş akışına geri dönüş sağlar.</div></div><div class="mt-3"><label class="muted" style="font-weight:900;font-size:12px;">Kullanıcı adı veya e-posta</label><input class="form-control js-ui-input" data-pref="forgot.identifier" placeholder="ornek@posta.com"></div>', {sub:'Giriş yardımı', footer:'<button class="btn btn-soft" data-bs-dismiss="modal">Kapat</button><a class="btn btn-grad" href="/login/">Girişe Dön</a>'});
      case 'change-password':
        return showModal('Şifre Değiştir', '<div class="row g-2"><div class="col-12"><label class="muted" style="font-weight:900;font-size:12px;">Mevcut şifre</label><input class="form-control" type="password"></div><div class="col-md-6"><label class="muted" style="font-weight:900;font-size:12px;">Yeni şifre</label><input class="form-control" type="password"></div><div class="col-md-6"><label class="muted" style="font-weight:900;font-size:12px;">Yeni şifre tekrar</label><input class="form-control" type="password"></div></div><div class="mt-3 muted" style="font-size:13px;">Demo modunda gerçek backend şifre mutasyonu yapılmaz; ekran akışı tamamlanmıştır.</div>', {sub:'Hesap güvenliği', footer:'<button class="btn btn-soft" data-bs-dismiss="modal">Kapat</button><button class="btn btn-grad" type="button" data-bs-dismiss="modal">Doğrula</button>'});
      case 'twofa':
        return showModal('2FA Durumu', '<div class="p-3" style="border:1px solid var(--line); border-radius:18px;"><div class="d-flex justify-content-between"><div><b>SMS doğrulama</b><div class="muted" style="font-size:13px;">Girişte OTP akışı aktif.</div></div><span class="badgex ok">Aktif</span></div></div><div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;"><b>Kapsam:</b> Login/register doğrulama ekranları 2 adımlı akışı temsil eder.</div>', {sub:'İki adımlı doğrulama'});
      case 'appointment-info':
        return showModal('Randevu Bilgisi', `<div class="row g-2"><div class="col-md-6"><div class="kpi"><div class="label">Sonraki Görüşme</div><div class="value" style="font-size:20px;">${esc(getPref('appointment.date','Planlanmadı'))}</div><div class="muted" style="font-size:12px;">Hekiminiz planladığında bildirim gelir.</div></div></div><div class="col-md-6"><div class="kpi"><div class="label">Hatırlatma</div><div class="value" style="font-size:20px;">Açık</div><div class="muted" style="font-size:12px;">Sağ üst bildirim alanıyla uyumlu.</div></div></div></div><div class="mt-3 p-3" style="border:1px solid var(--line); border-radius:18px;"><b>Not:</b> Bu buton artık boş değil; randevu özet kartını açar ve günlük kayıt ekranına yönlendirme sunar.</div>`, {sub:'Danışan randevu özeti', footer:'<a class="btn btn-grad" href="/patient/record/">Günlük Kayıt</a><button class="btn btn-soft" data-bs-dismiss="modal">Kapat</button>'});
      case 'chat-files':
        return showModal('Sohbet Dosyaları', '<div style="display:grid; gap:10px;"><div class="p-3" style="border:1px solid var(--line); border-radius:18px;"><b>Günlük kayıt özetleri</b><div class="muted" style="font-size:13px;">Kayıt metni ve analiz özeti ilgili ekranlarda tutulur.</div></div><div class="p-3" style="border:1px solid var(--line); border-radius:18px;"><b>Ses dosyaları</b><div class="muted" style="font-size:13px;">KVKK tasarımı gereği kalıcı arşivlenmez; STT sonrası imha varsayılır.</div></div></div>', {sub:'Dosya görünümü'});
      case 'chat-settings':
        return showModal('Sohbet Ayarları', `${switchRow('chat.enterSend','Enter ile gönder','Mesaj yazarken Enter tuşu gönderim yapar.', true)}${switchRow('chat.privacyRibbon','KVKK bilgi bandı','Sohbet ekranında KVKK uyarı bandını gösterir.', true)}${switchRow('chat.aiHints','AI duygu etiketi','Duygu Asistanı yanıtlarında sentiment çipini gösterir.', true)}`, {sub:'Mesajlaşma tercihleri'});
      default: return false;
    }
  }

  document.addEventListener('change', (e)=>{
    const pref = e.target.closest('.js-ui-pref, .js-ui-select, .js-ui-input');
    if(!pref) return;
    const key = pref.getAttribute('data-pref');
    if(!key) return;
    const val = pref.type === 'checkbox' ? pref.checked : pref.value;
    setPref(key, val);
  });
  document.addEventListener('click', (e)=>{
    const save = e.target.closest('[data-ui-save-modal]');
    if(save){
      $$('.js-ui-pref, .js-ui-select, .js-ui-input', $('#frontendActionModal')).forEach(el=>{
        const key = el.getAttribute('data-pref'); if(key) setPref(key, el.type==='checkbox' ? el.checked : el.value);
      });
      toast('Ayar kaydedildi.');
      const inst = bootstrap.Modal.getInstance($('#frontendActionModal')); if(inst) inst.hide();
      return;
    }
    const btn = e.target.closest('button, a.btn, a[href="#"]');
    if(!btn) return;
    const action = actionFromButton(btn);
    if(!action) return;
    const done = renderAction(action, btn);
    if(done !== false){ e.preventDefault(); e.stopPropagation(); }
  }, true);

  function restoreAccessibility(){
    if(getPref('access.largeFont', false)) document.body.classList.add('ui-large-font');
    if(getPref('access.highContrast', false)) document.body.classList.add('ui-high-contrast');
  }
  function addStyle(){
    if($('#frontendCompletionStyle')) return;
    const st = document.createElement('style');
    st.id = 'frontendCompletionStyle';
    st.textContent = `
      body.ui-large-font { font-size: 17px; }
      body.ui-large-font .muted { font-size: max(13px, 1em); }
      body.ui-high-contrast .cardx, body.ui-high-contrast .modal-content { border-color: rgba(0,0,0,.45) !important; }
      body.ui-high-contrast .muted { color: #111827 !important; }
      @media print { .topbar, .site-footer, .modal-backdrop, .offcanvas, .btn, .icon-btn { display:none !important; } .modal.show { position:static !important; display:block !important; } .modal-dialog { max-width:100% !important; } .modal-content { box-shadow:none !important; border:0 !important; } }
    `;
    document.head.appendChild(st);
  }

  document.addEventListener('DOMContentLoaded', ()=>{ addStyle(); restoreAccessibility(); });
  addStyle(); restoreAccessibility();
})();
