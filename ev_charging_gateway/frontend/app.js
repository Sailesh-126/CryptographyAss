/* =============================================================================
   EV Charging Payment Gateway — Frontend Application
   =============================================================================
   Sections:
     1.  App State
     2.  Navigation
     3.  API Helpers
     4.  Initialisation
     5.  Overview
     6.  Franchise
     7.  EV Owner
     8.  Kiosk
     9.  Payment
     10. Blockchain
     11. Audit Logs
     12. Quantum (Shor's Algorithm)
     13. ASCON Internals
     14. Shared Helpers
============================================================================= */


/* =============================================================================
   1. APP STATE
============================================================================= */
const state = {
  zones:       [],
  lastFID:     '',
  lastASCONKey:'',
  lastUID:     '',
  lastVMID:    '',
  lastKioskID: '',
  lastQR:      '',
  lastTxID:    '',
};

// tracks which kiosk IDs have been provisioned in this browser session
window._kiosks = {};


/* =============================================================================
   2. NAVIGATION
============================================================================= */
document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', () => {
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));

    item.classList.add('active');
    const view = document.getElementById('view-' + item.dataset.view);
    if (view) view.classList.add('active');

    // Lazy-load data for views that need it
    if (item.dataset.view === 'blockchain') loadBlockchain();
    if (item.dataset.view === 'logs')       loadLogs();
    if (item.dataset.view === 'overview')   loadOverview();
  });
});


/* =============================================================================
   3. API HELPERS
============================================================================= */

/**
 * Generic fetch wrapper.
 * GET  if body is null, POST with JSON body otherwise.
 */
async function api(path, body = null) {
  const opts = body
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    : { method: 'GET' };
  const response = await fetch(path, opts);
  return response.json();
}

/**
 * Show a brief toast notification.
 * @param {string} msg
 * @param {'ok'|'error'|'warn'} type
 */
function toast(msg, type = 'ok') {
  const el = document.createElement('div');
  el.className = 'toast' + (type === 'error' ? ' error' : type === 'warn' ? ' warn' : '');
  el.textContent = msg;
  document.getElementById('toast-container').appendChild(el);
  setTimeout(() => el.remove(), 3200);
}


/* =============================================================================
   4. INITIALISATION
============================================================================= */
async function init() {
  try {
    const r = await api('/api/zones');
    state.zones = r.zones || [];
    populateZoneSelects();
    document.getElementById('header-status').textContent = 'API: connected ✓';
    document.getElementById('header-status').style.color = 'var(--green)';
    loadOverview();
  } catch (e) {
    document.getElementById('header-status').textContent = 'API: offline ✗';
    document.getElementById('header-status').style.color = 'var(--red)';
  }
}

/** Populate every <select> that lists zones. */
function populateZoneSelects() {
  const opts = state.zones
    .map(z => `<option value="${z.zone_code}">${z.zone_code} — ${z.region_name} (${z.provider_name})</option>`)
    .join('');
  ['f-zone', 'o-zone'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.innerHTML = opts;
  });
}


/* =============================================================================
   5. OVERVIEW
============================================================================= */
async function loadOverview() {
  const bc     = await api('/api/blockchain');
  const blocks = bc.blocks || [];

  document.getElementById('ov-blocks').textContent = blocks.length;

  const cvEl = document.getElementById('ov-chain-status');
  cvEl.textContent = bc.chain_valid ? 'Chain integrity ✓' : '⚠ Chain tampered!';
  cvEl.style.color = bc.chain_valid ? 'var(--green)' : 'var(--red)';

  // Derive unique franchise / owner counts from the ledger
  const uniqueFIDs = new Set(blocks.map(b => b.fid).filter(Boolean));
  const uniqueUIDs = new Set(blocks.map(b => b.uid).filter(Boolean));
  document.getElementById('ov-franchises').textContent = uniqueFIDs.size || '—';
  document.getElementById('ov-owners').textContent     = uniqueUIDs.size || '—';
  document.getElementById('ov-kiosks').textContent     = Object.keys(window._kiosks).length || '—';

  drawArchSVG();
}

/** Render the system architecture SVG diagram. */
function drawArchSVG() {
  document.getElementById('arch-svg').innerHTML = `
  <svg viewBox="0 0 720 180" xmlns="http://www.w3.org/2000/svg"
       style="width:100%;max-width:720px;display:block;margin:0 auto;">
    <defs>
      <marker id="ah"  markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
        <path d="M0,0 L6,3 L0,6 z" fill="#243050"/>
      </marker>
      <marker id="ahg" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
        <path d="M0,0 L6,3 L0,6 z" fill="#00ff9d"/>
      </marker>
    </defs>

    <!-- Entity boxes -->
    <rect x="10"  y="60" width="130" height="60" rx="6" fill="#0f1629" stroke="#00ff9d" stroke-width="1.5"/>
    <text x="75"  y="85"  text-anchor="middle" fill="#00ff9d" font-family="Space Mono" font-size="11" font-weight="700">EV Owner</text>
    <text x="75"  y="102" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="9">VMID · PIN</text>

    <rect x="190" y="60" width="130" height="60" rx="6" fill="#0f1629" stroke="#ffb300" stroke-width="1.5"/>
    <text x="255" y="85"  text-anchor="middle" fill="#ffb300" font-family="Space Mono" font-size="11" font-weight="700">Kiosk</text>
    <text x="255" y="102" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="9">ASCON · QR</text>

    <rect x="370" y="60" width="130" height="60" rx="6" fill="#0f1629" stroke="#00b4ff" stroke-width="1.5"/>
    <text x="435" y="85"  text-anchor="middle" fill="#00b4ff" font-family="Space Mono" font-size="11" font-weight="700">Grid Authority</text>
    <text x="435" y="102" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="9">SQLite · SHA-3</text>

    <rect x="550" y="60" width="130" height="60" rx="6" fill="#0f1629" stroke="#9b59ff" stroke-width="1.5"/>
    <text x="615" y="85"  text-anchor="middle" fill="#9b59ff" font-family="Space Mono" font-size="11" font-weight="700">Blockchain</text>
    <text x="615" y="102" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="9">Ledger · Hashes</text>

    <!-- Forward arrows -->
    <line x1="140" y1="90" x2="185" y2="90" stroke="#243050" stroke-width="1.5" marker-end="url(#ah)"/>
    <line x1="320" y1="90" x2="365" y2="90" stroke="#243050" stroke-width="1.5" marker-end="url(#ah)"/>
    <line x1="500" y1="90" x2="545" y2="90" stroke="#243050" stroke-width="1.5" marker-end="url(#ah)"/>

    <!-- Arrow labels -->
    <text x="163" y="82" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="8">scan QR</text>
    <text x="343" y="82" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="8">auth req</text>
    <text x="523" y="82" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="8">record tx</text>

    <!-- Return dashed arrows -->
    <path d="M190,108 Q163,140 140,108" fill="none" stroke="#243050" stroke-width="1" stroke-dasharray="4,3" marker-end="url(#ah)"/>
    <text x="165" y="145" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="8">status</text>

    <path d="M370,108 Q343,140 320,108" fill="none" stroke="#243050" stroke-width="1" stroke-dasharray="4,3" marker-end="url(#ah)"/>
    <text x="345" y="145" text-anchor="middle" fill="#5a7090" font-family="Space Mono" font-size="8">approve</text>
  </svg>`;
}


/* =============================================================================
   6. FRANCHISE
============================================================================= */
async function registerFranchise() {
  const btn = document.getElementById('btn-reg-franchise');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>Registering...';

  const body = {
    name:            document.getElementById('f-name').value,
    zone_code:       document.getElementById('f-zone').value,
    password:        document.getElementById('f-pass').value,
    initial_balance: parseFloat(document.getElementById('f-bal').value) || 0,
  };

  if (!body.name || !body.zone_code || !body.password) {
    toast('Fill all fields', 'error');
    btn.disabled = false;
    btn.textContent = 'Register Station';
    return;
  }

  const r = await api('/api/franchise/register', body);
  btn.disabled = false;
  btn.textContent = 'Register Station';

  if (!r.ok) { toast(r.message, 'error'); return; }

  state.lastFID      = r.fid;
  state.lastASCONKey = r.ascon_key_hex;

  // Auto-fill kiosk provisioning panel
  document.getElementById('k-fid').value = r.fid;
  document.getElementById('k-key').value = r.ascon_key_hex;

  document.getElementById('franchise-result').innerHTML = `
    <div class="info-row"><span class="label">Status</span><span class="badge badge-green">REGISTERED</span></div>
    <div class="info-row"><span class="label">Franchise ID (FID)</span><span class="value green mono">${r.fid}</span></div>
    <div class="info-row"><span class="label">ASCON Key</span><span class="value mono" style="font-size:10px;">${r.ascon_key_hex}</span></div>
    <div class="info-row"><span class="label">Zone</span><span class="value">${body.zone_code}</span></div>
    <div class="info-row"><span class="label">Balance</span><span class="value">₹${body.initial_balance.toFixed(2)}</span></div>
    <div style="margin-top:10px;font-size:10px;color:var(--text-dim);">ℹ FID and ASCON key auto-filled in Kiosk Setup panel.</div>
  `;

  const cd = r.crypto_detail;
  document.getElementById('franchise-crypto-card').style.display = 'block';
  document.getElementById('franchise-crypto-detail').innerHTML = buildCryptoPanel(cd, [
    ['Algorithm',         cd.id_algo,                         'blue'],
    ['SHA-3 Input',       cd.id_input,                        'dim'],
    ['FID Result',        cd.id_truncated,                    'green'],
    ['ASCON Key (hex)',   cd.ascon_key_hex,                   'amber'],
    ['Key (32-bit words)',cd.ascon_key_words.join('  '),      'purple'],
    ['Key Note',          cd.ascon_key_note,                  'dim'],
  ]);

  toast(`Franchise registered! FID: ${r.fid}`);
}

async function lookupFranchise() {
  const fid = document.getElementById('lookup-fid').value.toUpperCase();
  if (!fid) return;

  const r  = await api('/api/franchise/info?fid=' + fid);
  const el = document.getElementById('franchise-lookup-result');

  if (!r.ok) {
    el.innerHTML = `<span class="red mono" style="font-size:11px;">${r.message}</span>`;
    return;
  }

  const f = r.franchise;
  el.innerHTML = `
    <div class="info-row"><span class="label">Name</span><span class="value">${f.name}</span></div>
    <div class="info-row"><span class="label">Zone</span><span class="value">${f.zone_code}</span></div>
    <div class="info-row"><span class="label">Balance</span><span class="value green">₹${f.balance.toFixed(2)}</span></div>
    <div class="info-row"><span class="label">Active</span><span class="value">${f.is_active ? 'Yes' : 'No'}</span></div>
    <div class="info-row"><span class="label">ASCON Key</span><span class="value mono" style="font-size:9px;">${f.ascon_key_hex || '—'}</span></div>
  `;
}


/* =============================================================================
   7. EV OWNER
============================================================================= */
async function registerOwner() {
  const body = {
    name:            document.getElementById('o-name').value,
    mobile:          document.getElementById('o-mobile').value,
    zone_code:       document.getElementById('o-zone').value,
    password:        document.getElementById('o-pass').value,
    pin:             document.getElementById('o-pin').value,
    initial_balance: parseFloat(document.getElementById('o-bal').value) || 0,
  };

  if (!body.name || !body.mobile || !body.zone_code || !body.password || !body.pin) {
    toast('Fill all fields', 'error');
    return;
  }

  const r = await api('/api/owner/register', body);
  if (!r.ok) { toast(r.message, 'error'); return; }

  state.lastUID  = r.uid;
  state.lastVMID = r.vmid;

  // Auto-fill related panels
  document.getElementById('topup-uid').value = r.uid;
  document.getElementById('pay-vmid').value  = r.vmid;

  document.getElementById('owner-result').innerHTML = `
    <div class="info-row"><span class="label">Status</span><span class="badge badge-green">REGISTERED</span></div>
    <div class="info-row"><span class="label">UID</span><span class="value green mono">${r.uid}</span></div>
    <div class="info-row"><span class="label">VMID</span><span class="value blue mono">${r.vmid}</span></div>
    <div class="info-row"><span class="label">Zone</span><span class="value">${body.zone_code}</span></div>
    <div class="info-row"><span class="label">Balance</span><span class="value">₹${body.initial_balance.toFixed(2)}</span></div>
    <div style="margin-top:10px;font-size:10px;color:var(--text-dim);">ℹ VMID auto-filled in Payment panel.</div>
  `;

  const cd = r.crypto_detail;
  document.getElementById('owner-crypto-card').style.display = 'block';
  document.getElementById('owner-crypto-detail').innerHTML = buildCryptoPanel(cd, [
    ['UID Algorithm',   cd.uid_algo,          'dim'],
    ['UID',             cd.uid,               'green'],
    ['VMID Input',      cd.vmid_input,        'dim'],
    ['VMID Algorithm',  cd.vmid_algo,         'dim'],
    ['VMID',            cd.vmid,              'blue'],
    ['PIN Storage',     cd.pin_stored,        'amber'],
    ['PIN Hash (preview)', cd.pin_hash_preview, 'dim'],
  ]);

  toast(`Owner registered! VMID: ${r.vmid}`);
}

async function topupOwner() {
  const uid    = document.getElementById('topup-uid').value.toUpperCase();
  const amount = parseFloat(document.getElementById('topup-amount').value);
  if (!uid || !amount) { toast('Fill UID and amount', 'error'); return; }

  const r  = await api('/api/owner/topup', { uid, amount });
  const el = document.getElementById('topup-result');

  if (!r.ok) {
    el.innerHTML = `<span class="red">${r.message}</span>`;
    toast(r.message, 'error');
    return;
  }
  el.innerHTML = `<span class="green">${r.message}</span>`;
  toast(r.message);
}

async function closeAccount() {
  const uid = document.getElementById('topup-uid').value.toUpperCase();
  if (!uid || !confirm('Close account ' + uid + '?')) return;

  const r  = await api('/api/owner/close', { uid });
  const el = document.getElementById('topup-result');

  if (!r.ok) {
    el.innerHTML = `<span class="red">${r.message}</span>`;
    toast(r.message, 'error');
    return;
  }
  el.innerHTML = `<span class="amber">${r.message}</span>`;
  toast(r.message, 'warn');
}


/* =============================================================================
   8. KIOSK
============================================================================= */
async function initKiosk() {
  const kiosk_id      = document.getElementById('k-id').value.trim();
  const fid           = document.getElementById('k-fid').value.toUpperCase();
  const ascon_key_hex = document.getElementById('k-key').value.trim();

  if (!kiosk_id || !fid || !ascon_key_hex) {
    toast('Fill kiosk ID, FID and ASCON key', 'error');
    return;
  }

  const r  = await api('/api/kiosk/init', { kiosk_id, fid, ascon_key_hex });
  const el = document.getElementById('kiosk-init-result');

  if (!r.ok) {
    el.innerHTML = `<span class="red">${r.message}</span>`;
    toast(r.message, 'error');
    return;
  }

  window._kiosks[kiosk_id] = true;
  state.lastKioskID = kiosk_id;

  document.getElementById('btn-gen-qr').disabled   = false;
  document.getElementById('pay-kiosk').value        = kiosk_id;
  document.getElementById('ov-kiosks').textContent  = Object.keys(window._kiosks).length;

  el.innerHTML = `<span class="green">✓ ${r.message}</span>`;
  toast(r.message);
}

async function generateQR() {
  const kiosk_id = document.getElementById('k-id').value.trim();
  const r        = await api('/api/kiosk/generate_qr', { kiosk_id });
  if (!r.ok) { toast(r.message, 'error'); return; }

  state.lastQR = r.qr_payload;

  // Render a real scannable QR code using qrcodejs
  const display = document.getElementById('qr-display');
  display.innerHTML = '<div class="qr-scan-overlay" id="qr-scan-overlay"></div>';
  try {
    new QRCode(display, {
      text: r.qr_payload,
      width: 180, height: 180,
      colorDark: '#000000', colorLight: '#ffffff',
      correctLevel: QRCode.CorrectLevel.M,
    });
  } catch (e) {
    display.innerHTML += '<div class="qr-placeholder" style="color:#333;">QR rendered (text fallback)</div>';
  }

  document.getElementById('qr-payload-display').style.display = 'block';
  document.getElementById('qr-payload-text').textContent = r.qr_payload;
  document.getElementById('qr-gen-result').innerHTML =
    `<span class="green">QR generated. Nonce: ${r.crypto_detail.nonce_hex.slice(0, 16)}...</span>`;

  // Show full ASCON crypto detail + state words
  const cd = r.crypto_detail;
  document.getElementById('qr-crypto-card').style.display = 'block';
  document.getElementById('qr-crypto-detail').innerHTML = `
    ${buildCryptoPanel(cd, [
      ['Algorithm',        cd.algorithm,                                 'amber'],
      ['Key (hex)',         cd.key_hex,                                  'dim'],
      ['Nonce (hex)',       cd.nonce_hex,                                'green'],
      ['Associated Data',  cd.associated_data,                          'dim'],
      ['Plaintext (FID)',  cd.plaintext_str + ' → ' + cd.plaintext_hex, 'white'],
      ['Ciphertext (hex)', cd.ciphertext_hex,                           'blue'],
      ['Auth Tag (hex)',    cd.tag_hex,                                  'purple'],
      ['Nonce Note',        cd.nonce_note,                              'dim'],
      ['QR Encoding',       cd.qr_encoding,                            'dim'],
    ])}
    <div style="margin-top:12px;">
      <div style="font-family:var(--mono);font-size:10px;color:var(--text-dim);margin-bottom:6px;">
        ASCON STATE — After Initialization (12-round p12):
      </div>
      <div class="state-grid">
        ${cd.state_after_init.map((w, i) => `<div class="state-word"><span class="label">S[${i}]</span>${w}</div>`).join('')}
      </div>
      <div style="font-family:var(--mono);font-size:10px;color:var(--text-dim);margin:8px 0 6px;">
        ASCON STATE — After AD (6-round p6):
      </div>
      <div class="state-grid">
        ${cd.state_after_ad.map((w, i) => `<div class="state-word"><span class="label">S[${i}]</span>${w}</div>`).join('')}
      </div>
    </div>
  `;

  toast('QR code generated with ASCON-128');
}

/** Animate the green scan-line overlay to simulate a phone scanning the QR. */
function simulateScan() {
  const overlay = document.getElementById('qr-scan-overlay');
  if (!overlay) return;
  overlay.classList.add('scanning');
  toast('Scanning QR code...');
  setTimeout(() => {
    overlay.classList.remove('scanning');
    toast('QR code scanned ✓');
  }, 1400);
}


/* =============================================================================
   9. PAYMENT
============================================================================= */
async function initiatePayment() {
  const btn = document.getElementById('btn-pay');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>Processing...';

  // Reset all step indicators
  for (let i = 1; i <= 6; i++) {
    const s = document.getElementById('step-' + i);
    s.className = 'pay-step';
    s.querySelector('.step-detail').textContent = 'Waiting...';
    s.querySelector('.step-num').textContent = String(i);
  }

  const kiosk_id = document.getElementById('pay-kiosk').value.trim();
  const vmid     = document.getElementById('pay-vmid').value.toUpperCase();
  const pin      = document.getElementById('pay-pin').value;
  const amount   = parseFloat(document.getElementById('pay-amount').value);

  if (!kiosk_id || !vmid || !pin || !amount) {
    toast('Fill all payment fields', 'error');
    btn.disabled = false;
    btn.textContent = '⚡ Pay Now';
    return;
  }

  // Animate step 1 immediately so the UI feels responsive
  setStep(1, 'active', 'Scanning QR code...');
  await sleep(300);

  const r = await api('/api/pay', { kiosk_id, vmid, pin, amount });

  btn.disabled = false;
  btn.textContent = '⚡ Pay Now';

  // Animate each step with a short delay between them
  if (r.steps) {
    for (const s of r.steps) {
      await sleep(350);
      setStep(s.step, s.ok ? 'ok' : 'fail', s.detail);
    }
  }

  if (r.ok && r.success) {
    state.lastTxID = r.tx_id || '';
    document.getElementById('refund-txid').value      = state.lastTxID;
    document.getElementById('refund-card').style.display = 'block';
    toast('✓ Payment authorized — ₹' + amount.toFixed(2));
  } else {
    toast(r.message || 'Payment failed', 'error');
  }

  // Show per-step crypto internals
  const cd = r.crypto_detail;
  if (cd) {
    document.getElementById('pay-crypto-card').style.display = 'block';
    document.getElementById('pay-crypto-detail').innerHTML = buildCryptoPanel(cd, [
      ['QR Nonce',           cd.qr_nonce.slice(0, 32) + '...',  'dim'],
      ['QR Ciphertext',      cd.qr_ct_hex,                      'blue'],
      ['Decrypted FID',      cd.decrypted_fid,                  'green'],
      ['PIN → SHA3-256',     cd.pin_sha3,                       'amber'],
      ['Payload Nonce',      cd.payload_nonce,                  'dim'],
      ['Payload Ciphertext', cd.payload_ct_preview,             'blue'],
      ['TX ID',              cd.grid_tx_id || '—',             'purple'],
      ['Block Hash',         cd.block_hash  || '—',            'purple'],
    ]);
  }

  loadOverview();
}

/**
 * Update a single payment-flow step indicator.
 * @param {number} n        Step number 1–6
 * @param {'active'|'ok'|'fail'} cls  Visual state
 * @param {string} detail   Descriptive text shown below the label
 */
function setStep(n, cls, detail) {
  const el  = document.getElementById('step-' + n);
  el.className = 'pay-step ' + cls;
  el.querySelector('.step-detail').textContent = detail;

  const num = el.querySelector('.step-num');
  if      (cls === 'ok')   num.textContent = '✓';
  else if (cls === 'fail') num.textContent = '✗';
  else                     num.textContent = String(n);
}

async function triggerRefund() {
  const tx_id = document.getElementById('refund-txid').value.trim();
  if (!tx_id) { toast('Enter TX ID', 'error'); return; }

  const r  = await api('/api/refund', { tx_id, reason: 'Hardware failure after successful payment' });
  const el = document.getElementById('refund-result');

  if (!r.ok) {
    el.innerHTML = `<span class="red">${r.message}</span>`;
    toast(r.message, 'error');
    return;
  }
  el.innerHTML = `<span class="amber">${r.message}</span>`;
  toast(r.message, 'warn');
  loadOverview();
}


/* =============================================================================
   10. BLOCKCHAIN
============================================================================= */
async function loadBlockchain() {
  const r     = await api('/api/blockchain');
  const badge = document.getElementById('chain-validity-badge');

  if (r.chain_valid) {
    badge.className   = 'chain-valid ok';
    badge.textContent = '● Chain Integrity: VALID ✓';
  } else {
    badge.className   = 'chain-valid fail';
    badge.textContent = '⚠ Chain Integrity: TAMPERED';
  }

  const container = document.getElementById('blockchain-container');
  if (!r.blocks || r.blocks.length === 0) {
    container.innerHTML = '<div style="font-family:var(--mono);font-size:11px;color:var(--text-dim);">No blocks yet. Complete a payment to create blocks.</div>';
    return;
  }

  let html = '<div class="block-chain">';
  r.blocks.forEach((b, idx) => {
    if (idx > 0) html += '<div class="block-connector"></div>';
    const isRefund = b.dispute_flag;
    const ts       = new Date(b.timestamp * 1000).toLocaleString();

    html += `
      <div class="block-item ${isRefund ? 'refund' : 'success'}">
        <div class="block-header">
          <span class="block-num">Block #${b.block_id}</span>
          <span class="block-status ${isRefund ? 'refund' : 'success'}">${isRefund ? 'REFUND' : 'SUCCESS'}</span>
          <span style="font-family:var(--mono);font-size:9px;color:var(--text-dim);margin-left:auto;">${ts}</span>
        </div>
        <div class="block-fields">
          <span class="k">TX ID</span>      <span class="v hash">${b.tx_id}</span>
          <span class="k">Block Hash</span> <span class="v hash">${b.block_hash}</span>
          <span class="k">Prev Hash</span>  <span class="v hash">${b.prev_hash}</span>
          <span class="k">UID</span>        <span class="v">${b.uid}</span>
          <span class="k">FID</span>        <span class="v">${b.fid}</span>
          <span class="k">Amount</span>     <span class="v ${isRefund ? 'amber' : 'green'}">₹${b.amount.toFixed(2)}</span>
        </div>
      </div>`;
  });
  html += '</div>';
  container.innerHTML = html;
}


/* =============================================================================
   11. AUDIT LOGS
============================================================================= */
async function loadLogs() {
  const r         = await api('/api/logs');
  const container = document.getElementById('logs-container');

  if (!r.logs || r.logs.length === 0) {
    container.innerHTML = '<div style="color:var(--text-dim);">No logs yet.</div>';
    return;
  }

  // Map event names to CSS colour classes
  const eventColor = {
    PAYMENT_SUCCESS:      'green',
    AUTH_FAIL:            'red',
    FRANCHISE_REGISTERED: 'blue',
    USER_REGISTERED:      'blue',
    TOP_UP:               'amber',
    REFUND_PROCESSED:     'amber',
    ACCOUNT_CLOSED:       'red',
  };

  container.innerHTML = r.logs.map(l => {
    const ts  = new Date(l.timestamp * 1000).toLocaleString();
    const col = eventColor[l.event] || 'dim';
    return `
      <div style="display:grid;grid-template-columns:170px 170px 1fr;gap:6px;
                  padding:5px 0;border-bottom:1px solid var(--border);align-items:baseline;">
        <span style="color:var(--text-dim);font-size:10px;">${ts}</span>
        <span class="${col}" style="font-size:10px;font-weight:700;">${l.event}</span>
        <span style="color:var(--text-mono);font-size:10px;word-break:break-all;">${l.details || ''}</span>
      </div>`;
  }).join('');
}


/* =============================================================================
   12. QUANTUM (SHOR'S ALGORITHM)
============================================================================= */
async function runQuantumAttack() {
  const btn = document.getElementById('btn-quantum');
  btn.disabled  = true;
  btn.innerHTML = '<span class="spinner"></span>Running Shor\'s...';

  const stepsEl = document.getElementById('shor-steps');
  stepsEl.style.display = 'flex';
  stepsEl.innerHTML = '';
  document.getElementById('attack-banner').classList.remove('show');

  const vmid = document.getElementById('q-vmid').value;
  const pin  = document.getElementById('q-pin').value;
  const r    = await api('/api/quantum/attack', { vmid, pin });

  btn.disabled  = false;
  btn.textContent = '⚛ Execute Shor\'s Algorithm';

  if (!r.ok) { toast(r.message, 'error'); return; }

  // Populate summary card
  document.getElementById('quantum-summary').innerHTML = `
    <div class="info-row"><span class="label">RSA Modulus N</span>    <span class="value mono">${r.N}</span></div>
    <div class="info-row"><span class="label">Public Exponent e</span><span class="value mono">${r.e}</span></div>
    <div class="info-row"><span class="label">Factors found</span>    <span class="value green mono">p=${r.p}, q=${r.q}</span></div>
    <div class="info-row"><span class="label">True d</span>           <span class="value mono">${r.true_d}</span></div>
    <div class="info-row">
      <span class="label">Recovered d</span>
      <span class="value ${r.true_d === r.recovered_d ? 'green' : 'red'} mono">${r.recovered_d}</span>
    </div>
    <div class="info-row"><span class="label">Time</span>             <span class="value">${r.elapsed_ms.toFixed(2)} ms</span></div>
    <div class="info-row">
      <span class="label">Attack</span>
      <span class="badge ${r.attack_success ? 'badge-red' : 'badge-green'}">${r.attack_success ? 'SUCCEEDED' : 'FAILED'}</span>
    </div>
  `;

  // Animate steps one by one
  for (const s of r.steps) {
    const div = document.createElement('div');
    div.className = 'shor-step';
    div.innerHTML = `
      <div class="s-label">Step ${s.step}: ${s.label}</div>
      <div class="s-detail">${s.detail}</div>
      <div class="s-math">${s.math}</div>`;
    stepsEl.appendChild(div);
    await sleep(200);
    div.classList.add('visible');
  }

  if (r.attack_success) {
    await sleep(400);
    document.getElementById('ab-recovered').textContent = r.decrypted;
    document.getElementById('attack-banner').classList.add('show');
    toast('⚠ RSA broken by Shor\'s Algorithm!', 'warn');
  }
}


/* =============================================================================
   13. ASCON INTERNALS
============================================================================= */
async function runAsconDemo() {
  const kiosk_id = state.lastKioskID;
  if (!kiosk_id) {
    toast('Provision a kiosk first to see live ASCON internals', 'warn');
    return;
  }

  // Re-use the QR-generation endpoint: it runs a full ASCON encrypt and
  // returns every internal state word, nonce, ciphertext, and tag.
  const r = await api('/api/kiosk/generate_qr', { kiosk_id });
  if (!r.ok) { toast(r.message, 'error'); return; }

  const cd = r.crypto_detail;
  document.getElementById('ascon-walkthrough').style.display = 'block';

  document.getElementById('ascon-detail').innerHTML = buildCryptoPanel(cd, [
    ['Algorithm',        cd.algorithm,                                      'amber'],
    ['Key (128-bit)',     cd.key_hex,                                       'green'],
    ['Nonce (128-bit)',   cd.nonce_hex,                                     'blue'],
    ['Plaintext',         cd.plaintext_str + ' (' + cd.plaintext_hex + ')', 'white'],
    ['Associated Data',  cd.associated_data,                               'dim'],
    ['Ciphertext',        cd.ciphertext_hex,                               'blue'],
    ['Auth Tag',          cd.tag_hex,                                      'purple'],
    ['Full CT+Tag',       cd.full_ct_hex,                                  'dim'],
    ['Init Rounds',       String(cd.permutation_rounds_init),              'dim'],
    ['Enc Rounds',        String(cd.permutation_rounds_enc),               'dim'],
  ]);

  document.getElementById('ascon-states').innerHTML = `
    <div style="font-family:var(--mono);font-size:10px;color:var(--text-dim);margin-bottom:6px;">
      After IV + Key + Nonce load (before p12):
    </div>
    <div class="state-grid">
      ${cd.state_initial.map((w, i) => `<div class="state-word"><span class="label">S[${i}]</span>${w}</div>`).join('')}
    </div>

    <div style="font-family:var(--mono);font-size:10px;color:var(--text-dim);margin:12px 0 6px;">
      After p12 + key whitening (Initialization complete):
    </div>
    <div class="state-grid">
      ${cd.state_after_init.map((w, i) => `<div class="state-word"><span class="label">S[${i}]</span>${w}</div>`).join('')}
    </div>

    <div style="font-family:var(--mono);font-size:10px;color:var(--text-dim);margin:12px 0 6px;">
      After Associated Data p6 + domain separation bit:
    </div>
    <div class="state-grid">
      ${cd.state_after_ad.map((w, i) => `<div class="state-word"><span class="label">S[${i}]</span>${w}</div>`).join('')}
    </div>

    <div style="margin-top:12px;font-family:var(--mono);font-size:10px;color:var(--text-dim);">
      Each state transition:
      <span style="color:var(--amber);">S-box (5-bit bitsliced)</span> →
      <span style="color:var(--blue);">Linear diffusion layer</span>.
      After all plaintext blocks:
      <span style="color:var(--purple);">p12 finalization → 128-bit authentication tag.</span>
    </div>
  `;

  toast('ASCON state shown for latest QR generation');
}


/* =============================================================================
   14. SHARED HELPERS
============================================================================= */

/**
 * Build an HTML "Cryptographic Internals" panel from a list of key-value rows.
 * @param {object} _cd  Raw crypto_detail object (unused here, rows are pre-built)
 * @param {Array}  rows Array of [label, value, colorClass] triples
 * @returns {string} HTML string
 */
function buildCryptoPanel(_cd, rows) {
  const rowsHtml = rows.map(([k, v, cls = 'green']) => `
    <div class="crypto-row">
      <div class="crypto-key">${k}</div>
      <div class="crypto-val ${cls}">${v}</div>
    </div>`).join('');

  return `
    <div class="crypto-panel">
      <div class="crypto-panel-header">Cryptographic Internals</div>
      ${rowsHtml}
    </div>`;
}

/** Promise-based sleep. */
function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}


// Boot the application
init();
