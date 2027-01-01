// VX Voice Input — Frontend Controller (Unified SQLite History + Dual-Mode Selector)

let appConfig = {
    setup_completed: false,
    mode: 'api',
    browser: 'chrome',
    transcribe_model: 'auto',
    translate_model: 'auto',
    has_api_key: false,
    api_key_hint: '',
    theme: 'dark',
    sidebar_collapsed: false,
    font_size: 15,
    theme: 'system',
    input_language: 'ur-PK',
    target_language: 'none',
    smart_polish: true,
    runtime_mode: 'native',
};

let sessions = [];
let currentSessionId = null;
let currentBlockId = null;
let isUserStopped = true;
let isRecognizing = false;
let isApiListening = false;
let apiEventSource = null;
let rawApiBuffer = '';
let rtlPrefixes = new Set(['ur', 'ar', 'fa', 'ps', 'sd', 'he', 'iw', 'yi', 'ug', 'dv', 'ku', 'ks']);
let languageFonts = {};
const loadedGoogleFonts = new Set([
    'Noto+Nastaliq+Urdu:wght@400;500;600;700',
    'Noto+Naskh+Arabic:wght@400;500;600;700',
    'Noto+Sans:wght@400;500;600;700',
    'Noto+Sans+Devanagari:wght@400;500;600;700',
]);
let selectionMode = false;
let selectedSetupMode = 'api';
let selectedBrowser = 'chrome';
let detectedBrowsers = {
    chrome: { installed: false },
    edge: { installed: false },
};
let saveTimer = null;

// DOM references
const editor = document.getElementById('editor');
const chatList = document.getElementById('chatList');
const statusText = document.getElementById('statusText');
const statusLabel = document.getElementById('statusLabel');
const micBtn = document.getElementById('micBtn');
const setupInlineView = document.getElementById('setupInlineView');
const editorWorkspace = document.getElementById('editorWorkspace');

const IS_FILE_PROTOCOL = window.location.protocol === 'file:';
const URL_PARAMS = new URLSearchParams(window.location.search);
const HOST_CONTEXT = URL_PARAMS.get('host') || 'native';

function setStatus(text, show = true) {
    statusLabel.innerText = text;
    if (show) {
        statusText.classList.remove('hidden');
    } else {
        statusText.classList.add('hidden');
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function apiJson(url, options = {}) {
    const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json' },
        ...options,
    });
    let payload = {};
    try {
        payload = await res.json();
    } catch (_) {
        payload = {};
    }
    if (!res.ok) {
        const msg = payload.error || `Request failed (${res.status})`;
        throw new Error(msg);
    }
    return payload;
}

async function persistConfig(updates) {
    try {
        appConfig = await apiJson('/api/config', {
            method: 'POST',
            body: JSON.stringify(updates),
        });
        updateModePill();
    } catch (err) {
        console.error('Failed to persist config:', err);
    }
}

function ensureGoogleFontLoaded(googleFontSpec) {
    if (!googleFontSpec || loadedGoogleFonts.has(googleFontSpec)) return;
    loadedGoogleFonts.add(googleFontSpec);
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = `https://fonts.googleapis.com/css2?family=${googleFontSpec}&display=swap`;
    document.head.appendChild(link);
}

function getFontProfile(langCode) {
    if (!langCode) return null;
    if (languageFonts[langCode]) return languageFonts[langCode];
    const base = String(langCode).split('-')[0];
    if (languageFonts[base]) return languageFonts[base];
    return null;
}

function applyLanguageTypography(block, langCode) {
    if (!block) return;
    const code = langCode || document.getElementById('inputLanguage').value || 'ur-PK';
    block.setAttribute('dir', isRtlLanguage(code) ? 'rtl' : 'ltr');
    block.setAttribute('lang', code);
    const profile = getFontProfile(code);
    if (profile) {
        ensureGoogleFontLoaded(profile.google_font);
        block.style.setProperty('--block-font', profile.font_family);
        block.style.setProperty('--block-lh', String(profile.line_height));
        block.style.setProperty('--block-scale', String(profile.font_scale));
        block.style.setProperty('--block-weight', String(profile.font_weight || 400));
    }
}

function upgradeExistingBlocksTypography() {
    editor.querySelectorAll('.chat-message').forEach((block) => {
        const savedLang = block.getAttribute('lang');
        const dir = block.getAttribute('dir');
        const inferredLang = savedLang || (dir === 'rtl' ? 'ur-PK' : 'en-US');
        applyLanguageTypography(block, inferredLang);
    });
}

function isRtlLanguage(code) {
    if (!code) return false;
    const prefix = String(code).toLowerCase().split('-')[0];
    return rtlPrefixes.has(prefix);
}

function updatePolishPill() {
    const btn = document.getElementById('smartPolishToggle');
    if (!btn) return;
    const enabled = appConfig.smart_polish !== false;
    btn.classList.toggle('active', enabled);
    btn.innerText = enabled ? 'Smart Polish: ON' : 'Smart Polish: OFF';
}

function toggleSmartPolish() {
    const next = !(appConfig.smart_polish !== false);
    appConfig.smart_polish = next;
    updatePolishPill();
    persistConfig({ smart_polish: next });
}

async function loadLanguageCatalog() {
    const inputSel = document.getElementById('inputLanguage');
    const targetSel = document.getElementById('targetLanguage');
    if (!inputSel || !targetSel) return;

    try {
        const catalog = await apiJson('/api/languages');
        if (Array.isArray(catalog.rtl_prefixes)) {
            rtlPrefixes = new Set(catalog.rtl_prefixes);
        }
        if (catalog.fonts_by_code && typeof catalog.fonts_by_code === 'object') {
            languageFonts = catalog.fonts_by_code;
        }

        const buildInputGroup = (label, items) => {
            const grp = document.createElement('optgroup');
            grp.label = label;
            items.forEach((item) => {
                const opt = document.createElement('option');
                opt.value = item.code;
                opt.textContent = item.name;
                grp.appendChild(opt);
            });
            return grp;
        };

        inputSel.innerHTML = '';
        inputSel.appendChild(buildInputGroup('Popular Languages', catalog.popular_input || []));
        inputSel.appendChild(buildInputGroup('All Supported Languages (A-Z)', catalog.all_input || []));

        const buildTargetGroup = (label, items) => {
            const grp = document.createElement('optgroup');
            grp.label = label;
            items.forEach((item) => {
                const opt = document.createElement('option');
                opt.value = item.target_code;
                opt.textContent = item.name;
                grp.appendChild(opt);
            });
            return grp;
        };

        targetSel.innerHTML = '';
        const noneOpt = document.createElement('option');
        noneOpt.value = 'none';
        noneOpt.textContent = 'No Translation';
        targetSel.appendChild(noneOpt);
        targetSel.appendChild(buildTargetGroup('Popular Languages', catalog.popular_target || []));
        targetSel.appendChild(buildTargetGroup('All Supported Languages (A-Z)', catalog.all_target || []));
    } catch (err) {
        console.warn('Could not load full language catalog:', err);
    }

    inputSel.value = appConfig.input_language || 'ur-PK';
    targetSel.value = appConfig.target_language || 'none';
    if (!inputSel.value) inputSel.value = 'ur-PK';
    if (!targetSel.value) targetSel.value = 'none';
}

function updateModePill() {
    const label = document.getElementById('activeModeLabel');
    if (!label) return;
    if (appConfig.mode === 'browser') {
        const bName = appConfig.browser === 'edge' ? 'Edge' : 'Chrome';
        label.innerText = `Browser Mode (${bName})`;
    } else {
        label.innerText = 'API Mode';
    }
}

const SVG_SUN = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line><line x1="21" y1="12" x2="23" y2="12"></line><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line></svg>`;
const SVG_MOON = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>`;
const SVG_EDIT = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 20h9"></path><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>`;
const SVG_TRASH = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>`;

function resolveTheme(themePref) {
    if (themePref === 'light' || themePref === 'dark') return themePref;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function applyTheme(themePref) {
    const pref = (themePref === 'light' || themePref === 'dark') ? themePref : 'system';
    const resolved = resolveTheme(pref);
    document.body.setAttribute('data-theme', resolved);
    const btn = document.getElementById('themeToggle');
    if (btn) btn.innerHTML = resolved === 'dark' ? SVG_SUN : SVG_MOON;
    const sel = document.getElementById('themeModeSelect');
    if (sel) sel.value = pref;
    return resolved;
}

function setTheme(nextTheme) {
    const pref = (nextTheme === 'light' || nextTheme === 'dark') ? nextTheme : 'system';
    appConfig.theme = pref;
    const resolved = applyTheme(pref);
    persistConfig({ theme: pref, resolved_theme: resolved });
}

function toggleTheme() {
    const isDark = document.body.getAttribute('data-theme') === 'dark';
    setTheme(isDark ? 'light' : 'dark');
}

if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
        if ((appConfig.theme || 'system') === 'system') {
            const resolved = applyTheme('system');
            persistConfig({ resolved_theme: resolved });
        }
    });
}

async function copyTextReliable(text) {
    const clean = (text || '').trim();
    if (!clean) return false;
    try {
        await apiJson('/api/clipboard', {
            method: 'POST',
            body: JSON.stringify({ text: clean }),
        });
        return true;
    } catch (_) {}
    try {
        await navigator.clipboard.writeText(clean);
        return true;
    } catch (_) {
        return false;
    }
}

function applyUiLanguage(lang) {
    const safe = lang === 'ur' ? 'ur' : 'en';
    document.documentElement.setAttribute('lang', safe);
    document.documentElement.setAttribute('dir', safe === 'ur' ? 'rtl' : 'ltr');
    const sel = document.getElementById('uiLanguageSelect');
    if (sel) sel.value = safe;
    if (typeof vxT === 'function') {
        document.querySelectorAll('[data-i18n]').forEach((el) => {
            const key = el.getAttribute('data-i18n');
            if (key) el.textContent = vxT(safe, key);
        });
        document.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
            const key = el.getAttribute('data-i18n-placeholder');
            if (key) el.setAttribute('placeholder', vxT(safe, key));
        });
    }
    updatePolishPill();
}

function changeUiLanguage(lang) {
    const safe = lang === 'ur' ? 'ur' : 'en';
    appConfig.ui_language = safe;
    applyUiLanguage(safe);
    persistConfig({ ui_language: safe });
}

function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    sidebar.classList.toggle('collapsed');
    persistConfig({ sidebar_collapsed: sidebar.classList.contains('collapsed') });
}

function changeFontSize(dir) {
    let next = (appConfig.font_size || 16) + dir * 2;
    next = Math.max(12, Math.min(48, next));
    appConfig.font_size = next;
    editor.style.fontSize = `${next}px`;
    persistConfig({ font_size: next });
}

function resetFontSize() {
    appConfig.font_size = 16;
    editor.style.fontSize = '16px';
    persistConfig({ font_size: 16 });
}

// ------------------------------------------------------------------
// Antigravity-Style Inline Two-Card Setup View
// ------------------------------------------------------------------
function selectSetupCard(mode) {
    selectedSetupMode = mode === 'browser' ? 'browser' : 'api';

    const cardBrowser = document.getElementById('cardBrowserMode');
    const cardApi = document.getElementById('cardApiMode');
    const panelBrowser = document.getElementById('panelBrowserMode');
    const panelApi = document.getElementById('panelApiMode');

    const isBrowser = selectedSetupMode === 'browser';
    cardBrowser.classList.toggle('selected', isBrowser);
    cardBrowser.setAttribute('aria-checked', String(isBrowser));
    cardApi.classList.toggle('selected', !isBrowser);
    cardApi.setAttribute('aria-checked', String(!isBrowser));

    panelBrowser.style.display = isBrowser ? 'flex' : 'none';
    panelApi.style.display = isBrowser ? 'none' : 'flex';

    document.getElementById('browserFeedback').innerText = '';
    document.getElementById('apiFeedback').innerText = '';
}

function selectBrowserSubcard(browser) {
    selectedBrowser = ['chrome', 'edge', 'safari'].includes(browser) ? browser : 'chrome';
    const subChrome = document.getElementById('subcardChrome');
    const subEdge = document.getElementById('subcardEdge');
    const subSafari = document.getElementById('subcardSafari');

    if (subChrome) {
        subChrome.classList.toggle('selected', selectedBrowser === 'chrome');
        subChrome.setAttribute('aria-checked', String(selectedBrowser === 'chrome'));
    }
    if (subEdge) {
        subEdge.classList.toggle('selected', selectedBrowser === 'edge');
        subEdge.setAttribute('aria-checked', String(selectedBrowser === 'edge'));
    }
    if (subSafari) {
        subSafari.classList.toggle('selected', selectedBrowser === 'safari');
        subSafari.setAttribute('aria-checked', String(selectedBrowser === 'safari'));
    }
    document.getElementById('browserFeedback').innerText = '';
}

// Custom Vespronix Confirm / Prompt Dialogs (never shows 127.0.0.1)
function showConfirmDialog({ title = 'Confirm', message = '', confirmText = 'Confirm', danger = false } = {}) {
    return new Promise((resolve) => {
        const modal = document.getElementById('appDialogModal');
        const titleEl = document.getElementById('appDialogTitle');
        const msgEl = document.getElementById('appDialogMessage');
        const inputEl = document.getElementById('appDialogInput');
        const cancelBtn = document.getElementById('appDialogCancelBtn');
        const confirmBtn = document.getElementById('appDialogConfirmBtn');

        titleEl.innerText = title;
        msgEl.innerText = message;
        inputEl.style.display = 'none';
        confirmBtn.innerText = confirmText;
        confirmBtn.className = danger ? 'danger-btn' : 'cta-btn';

        const cleanup = (result) => {
            modal.classList.remove('active');
            cancelBtn.onclick = null;
            confirmBtn.onclick = null;
            resolve(result);
        };

        cancelBtn.onclick = () => cleanup(false);
        confirmBtn.onclick = () => cleanup(true);
        modal.classList.add('active');
    });
}

function showPromptDialog({ title = 'Rename', message = '', defaultValue = '', confirmText = 'Save' } = {}) {
    return new Promise((resolve) => {
        const modal = document.getElementById('appDialogModal');
        const titleEl = document.getElementById('appDialogTitle');
        const msgEl = document.getElementById('appDialogMessage');
        const inputEl = document.getElementById('appDialogInput');
        const cancelBtn = document.getElementById('appDialogCancelBtn');
        const confirmBtn = document.getElementById('appDialogConfirmBtn');

        titleEl.innerText = title;
        msgEl.innerText = message;
        inputEl.style.display = 'block';
        inputEl.value = defaultValue || '';
        confirmBtn.innerText = confirmText;
        confirmBtn.className = 'cta-btn';

        const cleanup = (result) => {
            modal.classList.remove('active');
            cancelBtn.onclick = null;
            confirmBtn.onclick = null;
            inputEl.onkeydown = null;
            resolve(result);
        };

        cancelBtn.onclick = () => cleanup(null);
        confirmBtn.onclick = () => cleanup(inputEl.value);
        inputEl.onkeydown = (e) => {
            if (e.key === 'Enter') cleanup(inputEl.value);
            if (e.key === 'Escape') cleanup(null);
        };
        modal.classList.add('active');
        setTimeout(() => {
            inputEl.focus();
            inputEl.select();
        }, 40);
    });
}

async function toggleFloatingOverlay() {
    try {
        const res = await apiJson('/api/overlay/toggle', {
            method: 'POST',
            body: JSON.stringify({}),
        });
        appConfig.overlay_enabled = Boolean(res.visible);
        setStatus(res.visible ? 'Floating Mic Pill shown.' : 'Floating Mic Pill hidden.', true);
        setTimeout(() => setStatus('Ready', false), 2200);
    } catch (err) {
        setStatus(`Overlay toggle failed: ${err.message}`, true);
    }
}

async function clearApiKey() {
    const ok = await showConfirmDialog({
        title: 'Clear Saved API Key',
        message: 'Remove your saved Gemini API key from this computer? You can enter a new key anytime.',
        confirmText: 'Clear Key',
        danger: true,
    });
    if (!ok) return;
    try {
        appConfig = await apiJson('/api/config/key', { method: 'DELETE' });
        document.getElementById('apiKeyInput').value = '';
        document.getElementById('clearApiKeyBtn').style.display = 'none';
        document.getElementById('apiKeySavedHint').innerText = 'Saved API key removed.';
        document.getElementById('apiFeedback').innerText = '';
    } catch (err) {
        document.getElementById('apiFeedback').innerText = err.message;
    }
}

function toggleApiKeyVisibility() {
    const input = document.getElementById('apiKeyInput');
    const btn = document.getElementById('toggleKeyVisBtn');
    if (input.type === 'password') {
        input.type = 'text';
        btn.innerText = 'Hide';
    } else {
        input.type = 'password';
        btn.innerText = 'Show';
    }
}

async function refreshBrowserDetection() {
    try {
        detectedBrowsers = await apiJson('/api/browsers');
    } catch (_) {
        detectedBrowsers = { chrome: { installed: false }, edge: { installed: false } };
    }

    const updateBadge = (elId, info) => {
        const badge = document.getElementById(elId);
        if (!badge) return;
        badge.classList.remove('installed', 'missing');
        if (info && info.installed) {
            badge.innerText = 'Installed';
            badge.classList.add('installed');
        } else {
            badge.innerText = 'Not Detected';
            badge.classList.add('missing');
        }
    };

    updateBadge('chromeStatusBadge', detectedBrowsers.chrome);
    updateBadge('edgeStatusBadge', detectedBrowsers.edge);
}

async function populateSetupFromConfig() {
    selectSetupCard(appConfig.mode || 'api');
    selectBrowserSubcard(appConfig.browser || 'chrome');

    document.getElementById('transcribeModelSelect').value = appConfig.transcribe_model || 'auto';
    document.getElementById('translateModelSelect').value = appConfig.translate_model || 'auto';

    const inputEl = document.getElementById('apiKeyInput');
    const clearBtn = document.getElementById('clearApiKeyBtn');
    const hintEl = document.getElementById('apiKeySavedHint');
    inputEl.type = 'password';
    document.getElementById('toggleKeyVisBtn').innerText = 'Show';

    if (appConfig.has_api_key && !IS_FILE_PROTOCOL) {
        try {
            const keyData = await apiJson('/api/config/key', { method: 'POST', body: JSON.stringify({}) });
            inputEl.value = keyData.api_key || '';
        } catch (_) {
            inputEl.value = '';
        }
        clearBtn.style.display = 'inline-flex';
        hintEl.innerText = `Saved local key (${appConfig.api_key_hint}). Click Show to inspect or Clear Key to remove.`;
    } else {
        inputEl.value = '';
        clearBtn.style.display = 'none';
        hintEl.innerText = 'Never hardcoded or transmitted to Vespronix servers.';
    }

    const showBack = Boolean(appConfig.setup_completed);
    document.getElementById('cancelSetupBrowserBtn').style.display = showBack ? 'inline-flex' : 'none';
    document.getElementById('cancelSetupApiBtn').style.display = showBack ? 'inline-flex' : 'none';
}

function openSetupView() {
    if (isRecognizing && !isUserStopped) {
        toggleSpeech();
    }
    populateSetupFromConfig();
    refreshBrowserDetection();
    editorWorkspace.style.display = 'none';
    const settingsView = document.getElementById('settingsInlineView');
    if (settingsView) settingsView.style.display = 'none';
    setupInlineView.style.display = 'flex';
}

function closeSetupView() {
    setupInlineView.style.display = 'none';
    editorWorkspace.style.display = 'flex';
}

async function applyBrowserMode() {
    const feedback = document.getElementById('browserFeedback');
    const btn = document.getElementById('applyBrowserBtn');
    feedback.classList.remove('success');
    feedback.innerText = '';

    const info = detectedBrowsers[selectedBrowser];
    if (!info || !info.installed) {
        const label = selectedBrowser === 'edge' ? 'Microsoft Edge' : 'Google Chrome';
        feedback.innerText = `${label} is not installed on this system. Install it or choose API Mode.`;
        return;
    }

    btn.disabled = true;
    try {
        const res = await apiJson('/api/mode/switch', {
            method: 'POST',
            body: JSON.stringify({
                mode: 'browser',
                browser: selectedBrowser,
            }),
        });
        appConfig = res.config;
        updateModePill();
        feedback.classList.add('success');
        feedback.innerText = 'Launching dedicated browser window...';
        closeSetupView();
    } catch (err) {
        feedback.innerText = err.message;
    } finally {
        btn.disabled = false;
    }
}

async function saveApiMode() {
    const feedback = document.getElementById('apiFeedback');
    const btn = document.getElementById('saveApiModeBtn');
    feedback.classList.remove('success');
    feedback.innerText = '';

    if (IS_FILE_PROTOCOL) {
        feedback.innerText = 'Backend server is not running. Launch VX Voice Input via launcher.py or vx-voice-input.';
        return;
    }

    const rawKey = document.getElementById('apiKeyInput').value.trim();
    const transcribeModel = document.getElementById('transcribeModelSelect').value;
    const translateModel = document.getElementById('translateModelSelect').value;

    if (!rawKey && !appConfig.has_api_key) {
        feedback.innerText = 'Please enter your Gemini API key to save API Mode.';
        return;
    }

    btn.disabled = true;
    feedback.innerText = 'Validating Gemini API key...';
    try {
        await apiJson('/api/validate-key', {
            method: 'POST',
            body: JSON.stringify({ api_key: rawKey || undefined }),
        });
    } catch (err) {
        feedback.innerText = err.message || 'API key validation failed.';
        btn.disabled = false;
        return;
    }

    const payload = {
        mode: 'api',
        transcribe_model: transcribeModel,
        translate_model: translateModel,
    };
    if (rawKey) {
        payload.api_key = rawKey;
    }

    try {
        const res = await apiJson('/api/mode/switch', {
            method: 'POST',
            body: JSON.stringify(payload),
        });
        appConfig = res.config;
        updateModePill();
        document.getElementById('apiKeyInput').value = '';
        feedback.classList.add('success');
        feedback.innerText = 'API key verified and saved locally.';
        closeSetupView();
        setStatus('API Mode ready. Click the mic to start speaking.', true);
        setTimeout(() => setStatus('Ready', false), 3000);
    } catch (err) {
        feedback.innerText = err.message;
    } finally {
        btn.disabled = false;
    }
}

// ------------------------------------------------------------------
// Unified SQLite Sessions Logic
// ------------------------------------------------------------------
async function migrateLegacySessionsIfPresent() {
    try {
        const raw = localStorage.getItem('sa_dict_sessions');
        if (!raw) return;
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) {
            await apiJson('/api/sessions/import', {
                method: 'POST',
                body: JSON.stringify({ sessions: parsed }),
            });
        }
        localStorage.removeItem('sa_dict_sessions');
    } catch (err) {
        console.warn('Legacy session migration skipped:', err);
    }
}

async function loadSessionsFromServer() {
    const data = await apiJson('/api/sessions');
    sessions = Array.isArray(data.sessions) ? data.sessions : [];
    renderSidebar();
}

async function createNewSession() {
    if (isRecognizing && !isUserStopped) {
        toggleSpeech();
    }
    try {
        const created = await apiJson('/api/sessions', {
            method: 'POST',
            body: JSON.stringify({ title: 'New Dictation', content: '' }),
        });
        sessions.unshift(created);
        openSession(created.id);
    } catch (err) {
        setStatus(`Could not create session: ${err.message}`, true);
    }
}

function getDateGroupLabel(timestampMs) {
    const uiLang = appConfig.ui_language || 'en';
    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    const startOfYesterday = startOfToday - 86400000;
    const ts = Number(timestampMs || 0);
    if (ts >= startOfToday) return typeof vxT === 'function' ? vxT(uiLang, 'group_today') : 'Today';
    if (ts >= startOfYesterday) return typeof vxT === 'function' ? vxT(uiLang, 'group_yesterday') : 'Yesterday';
    return typeof vxT === 'function' ? vxT(uiLang, 'group_older') : 'Older';
}

function renderSidebar() {
    chatList.innerHTML = '';
    const searchEl = document.getElementById('sessionSearchInput');
    const query = (searchEl ? searchEl.value : '').trim().toLowerCase();

    const filtered = query
        ? sessions.filter((s) => `${s.title || ''} ${s.content || ''}`.toLowerCase().includes(query))
        : sessions;

    let lastGroup = '';
    filtered.forEach((sess) => {
        const groupLabel = getDateGroupLabel(sess.updated_at || sess.created_at);
        if (groupLabel !== lastGroup) {
            const grp = document.createElement('li');
            grp.className = 'chat-group-label';
            grp.innerText = groupLabel;
            chatList.appendChild(grp);
            lastGroup = groupLabel;
        }

        const li = document.createElement('li');
        li.className = 'chat-item';
        if (sess.id === currentSessionId) li.classList.add('active');

        const titleDiv = document.createElement('div');
        titleDiv.className = 'chat-title';
        titleDiv.id = `title-${sess.id}`;
        titleDiv.setAttribute('dir', 'auto');
        titleDiv.innerText = sess.title || 'New Dictation';

        const actionsDiv = document.createElement('div');
        actionsDiv.className = 'chat-actions';

        const renameBtn = document.createElement('button');
        renameBtn.type = 'button';
        renameBtn.title = 'Rename';
        renameBtn.innerHTML = SVG_EDIT;
        renameBtn.onclick = (e) => {
            e.stopPropagation();
            renameSession(sess.id);
        };

        const deleteBtn = document.createElement('button');
        deleteBtn.type = 'button';
        deleteBtn.title = 'Delete';
        deleteBtn.innerHTML = SVG_TRASH;
        deleteBtn.onclick = (e) => {
            e.stopPropagation();
            deleteSession(sess.id);
        };

        actionsDiv.appendChild(renameBtn);
        actionsDiv.appendChild(deleteBtn);
        li.appendChild(titleDiv);
        li.appendChild(actionsDiv);
        li.onclick = () => openSession(sess.id);
        chatList.appendChild(li);
    });
}

function updateEmptyState() {
    const emptyEl = document.getElementById('emptyState');
    const hasSession = Boolean(currentSessionId && sessions.some((s) => s.id === currentSessionId));
    if (emptyEl) {
        emptyEl.style.display = hasSession ? 'none' : 'flex';
    }
    if (!hasSession) {
        document.getElementById('sessionHeader').style.display = 'none';
    }
}

function openSession(id) {
    if ((isRecognizing || isApiListening) && !isUserStopped) {
        toggleSpeech();
    }
    closeSettings();
    closeSetupView();
    currentSessionId = id;
    const sess = sessions.find((s) => s.id === id);
    if (sess) {
        const safeHtml = typeof window.vxSanitizeSessionHtml === 'function'
            ? window.vxSanitizeSessionHtml(sess.content || '')
            : (sess.content || '');
        editor.innerHTML = safeHtml;
        upgradeExistingBlocksTypography();
        document.getElementById('sessionHeader').style.display = 'flex';
        document.getElementById('currentSessionTitle').innerText = sess.title || 'New Dictation';
    }
    updateEmptyState();
    renderSidebar();
    setTimeout(() => {
        const scrollEl = document.getElementById('mainContentScroll');
        if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
    }, 80);
}

async function renameSession(id) {
    const sess = sessions.find((s) => s.id === id);
    if (!sess) return;
    const newTitle = await showPromptDialog({
        title: 'Rename Dictation',
        message: 'Enter a new title for this session:',
        defaultValue: sess.title,
        confirmText: 'Save Title',
    });
    if (!newTitle || !newTitle.trim()) return;

    try {
        const updated = await apiJson(`/api/sessions/${encodeURIComponent(id)}`, {
            method: 'PUT',
            body: JSON.stringify({ title: newTitle.trim() }),
        });
        Object.assign(sess, updated);
        if (currentSessionId === id) {
            document.getElementById('currentSessionTitle').innerText = sess.title;
        }
        renderSidebar();
    } catch (err) {
        setStatus(`Rename failed: ${err.message}`, true);
    }
}

async function deleteSession(id) {
    const ok = await showConfirmDialog({
        title: 'Delete Dictation',
        message: 'Are you sure you want to permanently delete this dictation session?',
        confirmText: 'Delete',
        danger: true,
    });
    if (!ok) return;
    const snapshot = sessions.find((s) => s.id === id) ? { ...sessions.find((s) => s.id === id) } : null;
    try {
        await apiJson(`/api/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' });
        sessions = sessions.filter((s) => s.id !== id);
        if (currentSessionId === id) {
            if (sessions.length > 0) {
                openSession(sessions[0].id);
            } else {
                editor.innerHTML = '';
                currentSessionId = null;
                updateEmptyState();
                renderSidebar();
            }
        } else {
            renderSidebar();
        }
        if (snapshot && typeof window.showUndoToast === 'function') {
            window.showUndoToast('Session deleted.', async () => {
                try {
                    const restored = await apiJson('/api/sessions', {
                        method: 'POST',
                        body: JSON.stringify({ title: snapshot.title, content: snapshot.content }),
                    });
                    sessions.unshift(restored);
                    openSession(restored.id);
                    if (typeof window.announceSr === 'function') window.announceSr('Session restored.');
                } catch (_) {}
            });
        }
    } catch (err) {
        setStatus(`Delete failed: ${err.message}`, true);
    }
}

function saveEditorContent() {
    if (!currentSessionId) return;
    const sess = sessions.find((s) => s.id === currentSessionId);
    if (!sess) return;

    if (sess.title === 'New Dictation') {
        const firstText = extractCleanText(editor);
        if (firstText.length > 0) {
            sess.title = firstText.substring(0, 34) + (firstText.length > 34 ? '...' : '');
            document.getElementById('currentSessionTitle').innerText = sess.title;
        }
    }
    sess.content = editor.innerHTML;
    renderSidebar();

    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
        apiJson(`/api/sessions/${encodeURIComponent(sess.id)}`, {
            method: 'PUT',
            body: JSON.stringify({ title: sess.title, content: sess.content }),
        }).catch((err) => console.error('Failed to sync session:', err));
    }, 250);
}

function extractCleanText(root) {
    const cloned = root.cloneNode(true);
    cloned.querySelectorAll('.chat-timestamp, .para-checkbox, .interim-span').forEach((el) => el.remove());
    return (cloned.innerText || '').trim();
}

async function copyBlock(blockId) {
    const block = document.getElementById(blockId);
    if (!block) return;
    const content = block.querySelector('.chat-content');
    if (!content) return;
    const text = extractCleanText(content);
    const ok = await copyTextReliable(text);
    const btn = block.querySelector('.msg-copy-btn');
    if (!btn) return;
    const orig = btn.innerText;
    btn.innerText = ok ? 'Copied!' : 'Copy failed';
    setTimeout(() => {
        btn.innerText = orig;
    }, 1600);
}

async function copyFullSession() {
    let allText = '';
    document.querySelectorAll('.chat-content').forEach((el) => {
        const t = extractCleanText(el);
        if (t) allText += `${t}\n\n`;
    });
    if (!allText.trim()) return;
    const ok = await copyTextReliable(allText.trim());
    setStatus(ok ? 'Session copied!' : 'Copy failed', true);
    setTimeout(() => setStatus('Ready', false), 2000);
}

function updateSelectionBarCount() {
    const all = Array.from(document.querySelectorAll('.para-checkbox'));
    const checked = all.filter((c) => c.checked);
    const label = document.getElementById('selectionCountLabel');
    if (label) {
        label.innerText = `${checked.length} of ${all.length} selected`;
    }
    const toggleBtn = document.getElementById('selectAllToggleBtn');
    if (toggleBtn) {
        const uiLang = appConfig.ui_language || 'en';
        const allSelected = all.length > 0 && checked.length === all.length;
        toggleBtn.innerText = typeof vxT === 'function'
            ? vxT(uiLang, allSelected ? 'deselect_all' : 'select_all')
            : (allSelected ? 'Deselect All' : 'Select All');
    }
}

function toggleSelectAllBlocks() {
    const all = Array.from(document.querySelectorAll('.para-checkbox'));
    const allSelected = all.length > 0 && all.every((c) => c.checked);
    all.forEach((chk) => {
        chk.checked = !allSelected;
    });
    updateSelectionBarCount();
}

function toggleSelectionMode() {
    selectionMode = !selectionMode;
    const normalBar = document.getElementById('sessionNormalBar');
    const cab = document.getElementById('contextualActionBar');
    if (selectionMode) {
        document.body.classList.add('selection-mode-active');
        if (normalBar) normalBar.style.display = 'none';
        if (cab) cab.style.display = 'flex';
        document.querySelectorAll('.para-checkbox').forEach((chk) => {
            chk.checked = false;
            chk.onchange = () => updateSelectionBarCount();
        });
        updateSelectionBarCount();
    } else {
        document.body.classList.remove('selection-mode-active');
        if (cab) cab.style.display = 'none';
        if (normalBar) normalBar.style.display = 'flex';
    }
}

function toggleBlockSelection(blockId) {
    if (!selectionMode) return;
    const chk = document.getElementById(`chk-${blockId}`);
    if (chk) {
        chk.checked = !chk.checked;
        updateSelectionBarCount();
    }
}

async function copySelected() {
    const blocks = getSelectedBlocks();
    if (blocks.length === 0) {
        setStatus('No paragraphs selected.', true);
        setTimeout(() => setStatus('Ready', false), 2000);
        return;
    }
    const text = blocks
        .map((b) => {
            const c = b.querySelector('.chat-content');
            return c ? extractCleanText(c) : '';
        })
        .filter(Boolean)
        .join('\n\n');
    const ok = await copyTextReliable(text);
    setStatus(ok ? 'Selected paragraphs copied!' : 'Copy failed', true);
    setTimeout(() => setStatus('Ready', false), 2000);
    toggleSelectionMode();
}

async function deleteSelected() {
    const blocks = getSelectedBlocks();
    if (blocks.length === 0) return;
    const ok = await showConfirmDialog({
        title: 'Delete Selected Paragraphs',
        message: `Are you sure you want to delete ${blocks.length} selected paragraph(s)?`,
        confirmText: 'Delete Selected',
        danger: true,
    });
    if (ok) {
        blocks.forEach((b) => b.remove());
        saveEditorContent();
        toggleSelectionMode();
    }
}

// ------------------------------------------------------------------
// Browser Mode Speech Recognition (W3C Web Speech API)
// ------------------------------------------------------------------
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

function formatCustomDate(date) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const d = String(date.getDate()).padStart(2, '0');
    const m = months[date.getMonth()];
    const y = date.getFullYear();
    let hours = date.getHours();
    const minutes = String(date.getMinutes()).padStart(2, '0');
    const ampm = hours >= 12 ? 'PM' : 'AM';
    hours = hours % 12 || 12;
    return `${d} ${m} ${y}, ${String(hours).padStart(2, '0')}:${minutes} ${ampm}`;
}

if (SpeechRecognition) {
    recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onstart = () => {
        isRecognizing = true;
        micBtn.classList.add('active');
        setStatus('Listening...', true);

        if (!currentBlockId) {
            const blockId = `block-${Date.now()}`;
            currentBlockId = blockId;
            const block = document.createElement('div');
            block.className = 'chat-message';
            block.id = blockId;

            const lang = document.getElementById('inputLanguage').value;
            block.setAttribute('dir', lang.startsWith('ur') || lang.startsWith('ar') ? 'rtl' : 'ltr');
            block.setAttribute('onclick', `toggleBlockSelection('${blockId}')`);
            block.innerHTML = `
                <div class="chat-content" contenteditable="true" oninput="saveEditorContent()"></div>
                <div class="chat-timestamp" id="ts-${blockId}" style="display:none;"></div>
                <input type="checkbox" class="para-checkbox" id="chk-${blockId}" onclick="event.stopPropagation()">
            `;
            editor.appendChild(block);
            applyLanguageTypography(block, lang);
        }

        const scrollEl = document.getElementById('mainContentScroll');
        if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
    };

    recognition.onerror = (event) => {
        if (event.error !== 'no-speech') {
            let msg = `Mic Error: ${event.error}`;
            if (event.error === 'network') {
                msg = 'Browser speech server unreachable (common on Edge). Switch to Google Chrome or Gemini API Mode.';
            } else if (event.error === 'not-allowed') {
                msg = 'Microphone / Speech Recognition permission denied.';
            }
            setStatus(msg, true);
            fetch('/api/log', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ category: 'browser_stt', message: `error=${event.error}`, level: 'ERROR' }),
            }).catch(() => {});
            setTimeout(() => setStatus('Ready', false), 5000);
        }
    };

    recognition.onend = () => {
        isRecognizing = false;
        if (!isUserStopped) {
            try {
                recognition.start();
            } catch (_) {
                finalizeMicStop();
            }
        } else {
            finalizeMicStop();
        }
    };

    recognition.onresult = (event) => {
        let interim = '';
        let finalChunk = '';
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
            if (event.results[i].isFinal) {
                finalChunk += `${event.results[i][0].transcript.trim()} `;
            } else {
                interim += event.results[i][0].transcript;
            }
        }

        if (!currentBlockId) return;
        const block = document.getElementById(currentBlockId);
        if (!block) return;
        const contentDiv = block.querySelector('.chat-content');

        if (finalChunk) {
            // Keep live text in the spoken language while speaking;
            // rule polish and translation run cleanly once when the user clicks Stop.
            const existingInterim = contentDiv.querySelector('.interim-span');
            const textNode = document.createTextNode(finalChunk);
            if (existingInterim) {
                contentDiv.insertBefore(textNode, existingInterim);
            } else {
                contentDiv.appendChild(textNode);
            }
            saveEditorContent();
        }

        let interimSpan = contentDiv.querySelector('.interim-span');
        if (!interimSpan) {
            interimSpan = document.createElement('span');
            interimSpan.className = 'interim-span';
            interimSpan.style.color = 'var(--text-meta)';
            interimSpan.style.fontStyle = 'italic';
            contentDiv.appendChild(interimSpan);
        }
        interimSpan.innerText = interim;
    };
}

function finalizeMicStop() {
    micBtn.classList.remove('active');
    setStatus('Ready', false);
    if (typeof window.announceSr === 'function') window.announceSr('Dictation stopped.');

    if (!currentBlockId) return;
    const blockId = currentBlockId;
    const block = document.getElementById(blockId);
    currentBlockId = null;
    if (block) {
        const contentDiv = block.querySelector('.chat-content');
        const interimSpan = contentDiv.querySelector('.interim-span');
        if (interimSpan) interimSpan.remove();

        const rawText = extractCleanText(contentDiv);
        if (!rawText) {
            block.remove();
            saveEditorContent();
            return;
        }
        const tsDiv = block.querySelector('.chat-timestamp');
        tsDiv.style.display = 'flex';
        tsDiv.innerHTML = `
            <span>${formatCustomDate(new Date())}</span>
            <button type="button" class="msg-copy-btn" onclick="copyBlock('${blockId}')">Copy</button>
            <button type="button" class="msg-delete-btn" onclick="deleteBlock('${blockId}')">Delete</button>
        `;
        saveEditorContent();

        // Browser Mode stop-only offline rule polish (+ translation if enabled)
        const srcFull = (document.getElementById('inputLanguage') || {}).value || 'ur-PK';
        const srcCode = srcFull.split('-')[0];
        const tgtLang = (document.getElementById('targetLanguage') || {}).value || 'none';
        const shouldTranslate = tgtLang !== 'none' && tgtLang !== srcCode;

        (async () => {
            try {
                setStatus('Polishing...', true);
                const pRes = await apiJson('/api/rule-polish', {
                    method: 'POST',
                    body: JSON.stringify({
                        text: rawText,
                        source_lang: srcFull,
                        voice_commands: appConfig.voice_commands !== false,
                    }),
                });
                let outText = (pRes && pRes.text) ? pRes.text : rawText;
                if (shouldTranslate && typeof translateBrowserMode === 'function') {
                    setStatus('Translating...', true);
                    const translated = await translateBrowserMode(outText, srcCode, tgtLang);
                    const tpRes = await apiJson('/api/rule-polish', {
                        method: 'POST',
                        body: JSON.stringify({
                            text: translated,
                            source_lang: tgtLang,
                            voice_commands: false,
                        }),
                    });
                    outText = (tpRes && tpRes.text) ? tpRes.text : translated;
                    applyLanguageTypography(block, tgtLang);
                }
                if (contentDiv && outText) {
                    contentDiv.innerHTML = escapeHtml(outText).replace(/\n/g, '<br>');
                    saveEditorContent();
                }
            } catch (_) {
                // Keep raw spoken text on any offline/translation error
            } finally {
                setStatus('Ready', false);
            }
        })();
        return;
    }
    saveEditorContent();
}

function ensureActiveBlock() {
    if (currentBlockId) {
        const existing = document.getElementById(currentBlockId);
        if (existing) return existing;
    }
    const blockId = `block-${Date.now()}`;
    currentBlockId = blockId;
    const block = document.createElement('div');
    block.className = 'chat-message';
    block.id = blockId;

    const lang = document.getElementById('inputLanguage').value;
    applyLanguageTypography(block, lang);
    block.setAttribute('onclick', `toggleBlockSelection('${blockId}')`);
    block.innerHTML = `
        <div class="chat-content" contenteditable="true" oninput="saveEditorContent()"></div>
        <div class="chat-timestamp" id="ts-${blockId}" style="display:none;"></div>
        <input type="checkbox" class="para-checkbox" id="chk-${blockId}" onclick="event.stopPropagation()">
    `;
    editor.appendChild(block);
    return block;
}

function appendFinalTranscript(finalChunk, useApiTranslate = false) {
    if (!finalChunk || !finalChunk.trim()) return;
    const block = ensureActiveBlock();
    const contentDiv = block.querySelector('.chat-content');
    const tgtLang = document.getElementById('targetLanguage').value;
    const srcLang = document.getElementById('inputLanguage').value.split('-')[0];
    const shouldTranslate = tgtLang !== 'none' && tgtLang !== srcLang;

    if (shouldTranslate) {
        const loaderId = `loader-tr-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
        const span = document.createElement('span');
        span.id = loaderId;
        span.style.color = 'var(--brand-start)';
        span.innerText = ' [Translating...] ';
        const existingInterim = contentDiv.querySelector('.interim-span');
        if (existingInterim) {
            contentDiv.insertBefore(span, existingInterim);
        } else {
            contentDiv.appendChild(span);
        }

        const promise = useApiTranslate
            ? apiJson('/api/translate', {
                  method: 'POST',
                  body: JSON.stringify({
                      text: finalChunk,
                      source_lang: document.getElementById('inputLanguage').value,
                      target_lang: tgtLang,
                  }),
              }).then((res) => res.translated || finalChunk)
            : translateBrowserMode(finalChunk, srcLang, tgtLang);

        promise
            .then((translated) => {
                const fresh = document.getElementById(loaderId);
                if (fresh) {
                    fresh.outerHTML = `${escapeHtml(translated)} `;
                    saveEditorContent();
                }
            })
            .catch((err) => {
                const fresh = document.getElementById(loaderId);
                if (fresh) {
                    fresh.outerHTML = `${escapeHtml(finalChunk)} `;
                }
                setStatus(`Translation error: ${err.message}`, true);
                saveEditorContent();
            });
    } else {
        const existingInterim = contentDiv.querySelector('.interim-span');
        const textNode = document.createTextNode(`${finalChunk.trim()} `);
        if (existingInterim) {
            contentDiv.insertBefore(textNode, existingInterim);
        } else {
            contentDiv.appendChild(textNode);
        }
        saveEditorContent();
    }

    const scrollEl = document.getElementById('mainContentScroll');
    if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
}

function updateInterimTranscript(interimText) {
    const block = ensureActiveBlock();
    const contentDiv = block.querySelector('.chat-content');
    let interimSpan = contentDiv.querySelector('.interim-span');
    if (!interimSpan) {
        interimSpan = document.createElement('span');
        interimSpan.className = 'interim-span';
        interimSpan.style.color = 'var(--text-meta)';
        interimSpan.style.fontStyle = 'italic';
        contentDiv.appendChild(interimSpan);
    }
    interimSpan.innerText = interimText || '';
}

function closeApiEventSource() {
    if (apiEventSource) {
        apiEventSource.close();
        apiEventSource = null;
    }
}

async function runPolishOnActiveBlock(blockId, rawText) {
    const clean = (rawText || '').trim();
    if (!clean) return;
    const srcLang = document.getElementById('inputLanguage').value;
    const tgtLang = document.getElementById('targetLanguage').value;
    const srcBase = srcLang.split('-')[0];
    const isTranslating = tgtLang && tgtLang !== 'none' && tgtLang !== srcBase;
    const shouldPolish = appConfig.smart_polish !== false || isTranslating;
    if (!shouldPolish) return;

    const block = document.getElementById(blockId);
    if (!block) return;

    setStatus(isTranslating ? 'Polishing & translating...' : 'Polishing transcript...', true);
    try {
        const res = await apiJson('/api/polish', {
            method: 'POST',
            body: JSON.stringify({
                text: clean,
                source_lang: srcLang,
                target_lang: tgtLang,
                smart_polish: appConfig.smart_polish !== false,
            }),
        });
        const output = (res.text || res.translated || '').trim();
        if (output) {
            const contentDiv = block.querySelector('.chat-content');
            if (contentDiv) {
                contentDiv.textContent = output;
                const outLang = isTranslating ? tgtLang : srcLang;
                applyLanguageTypography(block, outLang);
                saveEditorContent();
            }
        }
    } catch (err) {
        setStatus(`Smart Polish skipped: ${err.message}`, true);
    }
}

async function startApiDictation() {
    if (!appConfig.has_api_key) {
        setStatus('Please enter your Gemini API key first.', true);
        openSetupView();
        return;
    }

    if (!currentSessionId) {
        await createNewSession();
    }

    isUserStopped = false;
    isApiListening = true;
    rawApiBuffer = '';
    micBtn.classList.add('active');
    setStatus('Connecting to Gemini Live...', true);
    ensureActiveBlock();

    closeApiEventSource();
    apiEventSource = new EventSource('/api/stt/events');

    apiEventSource.addEventListener('status', (ev) => {
        try {
            const payload = JSON.parse(ev.data);
            setStatus(payload.message || 'Listening...', true);
        } catch (_) {}
    });

    apiEventSource.addEventListener('interim', (ev) => {
        try {
            const payload = JSON.parse(ev.data);
            updateInterimTranscript(payload.text || '');
        } catch (_) {}
    });

    apiEventSource.addEventListener('final', (ev) => {
        try {
            const payload = JSON.parse(ev.data);
            const chunk = (payload.text || '').trim();
            if (!chunk) return;
            updateInterimTranscript('');
            rawApiBuffer = rawApiBuffer ? `${rawApiBuffer} ${chunk}` : chunk;
            const block = ensureActiveBlock();
            const contentDiv = block.querySelector('.chat-content');
            const existingInterim = contentDiv.querySelector('.interim-span');
            const textNode = document.createTextNode(`${chunk} `);
            if (existingInterim) {
                contentDiv.insertBefore(textNode, existingInterim);
            } else {
                contentDiv.appendChild(textNode);
            }
            saveEditorContent();
        } catch (_) {}
    });

    apiEventSource.addEventListener('turn_complete', () => {
        // Keep raw spoken words live while mic stays ON; Polish (+ Translate if enabled) runs once on Stop.
    });

    apiEventSource.addEventListener('error', (ev) => {
        if (!ev.data) return;
        try {
            const payload = JSON.parse(ev.data);
            setStatus(payload.message || 'Live transcription error.', true);
        } catch (_) {}
    });

    apiEventSource.addEventListener('stopped', async () => {
        if (isApiListening) {
            const snapshot = rawApiBuffer;
            const blockId = currentBlockId;
            isApiListening = false;
            isUserStopped = true;
            closeApiEventSource();
            if (snapshot && blockId) {
                await runPolishOnActiveBlock(blockId, snapshot);
            }
            rawApiBuffer = '';
            finalizeMicStop();
        }
    });

    try {
        await apiJson('/api/stt/start', {
            method: 'POST',
            body: JSON.stringify({
                input_language: document.getElementById('inputLanguage').value,
                smart_polish: appConfig.smart_polish !== false,
            }),
        });
    } catch (err) {
        isApiListening = false;
        isUserStopped = true;
        closeApiEventSource();
        finalizeMicStop();
        setStatus(err.message || 'Failed to start API Mode dictation.', true);
    }
}

async function stopApiDictation() {
    isUserStopped = true;
    setStatus('Stopping...', true);
    try {
        await apiJson('/api/stt/stop', { method: 'POST', body: '{}' });
    } catch (_) {}
    setTimeout(() => {
        if (isApiListening) {
            isApiListening = false;
            closeApiEventSource();
            finalizeMicStop();
        }
    }, 350);
}

function playAudioChime(kind) {
    if (appConfig.audio_chime === false) return;
    fetch('/api/audio/chime', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ kind: kind === 'stop' ? 'stop' : 'start' }),
    }).catch(() => {});
}

async function toggleSpeech() {
    if (IS_FILE_PROTOCOL) {
        setStatus('Backend server not running. Launch via launcher.py.', true);
        return;
    }

    if (appConfig.mode === 'api' && HOST_CONTEXT === 'native') {
        if (isApiListening) {
            playAudioChime('stop');
            await stopApiDictation();
        } else {
            playAudioChime('start');
            await startApiDictation();
        }
        return;
    }

    if (!recognition) {
        setStatus('Speech API unavailable in this window. Switch to Browser Mode (Chrome/Edge).', true);
        setTimeout(() => setStatus('Ready', false), 4500);
        return;
    }

    if (!currentSessionId) {
        await createNewSession();
    }

    recognition.lang = document.getElementById('inputLanguage').value;
    if (isRecognizing && !isUserStopped) {
        isUserStopped = true;
        playAudioChime('stop');
        recognition.stop();
    } else {
        isUserStopped = false;
        if (!isRecognizing) {
            playAudioChime('start');
            recognition.start();
        }
    }
}

async function translateBrowserMode(text, sourceLang, targetLang) {
    if (!text || !text.trim()) return text;
    const url = `https://translate.googleapis.com/translate_a/single?client=gtx&sl=${encodeURIComponent(sourceLang)}&tl=${encodeURIComponent(targetLang)}&dt=t&q=${encodeURIComponent(text)}`;
    try {
        const res = await fetch(url);
        const data = await res.json();
        return data[0].map((item) => item[0]).join('');
    } catch (_) {
        return text;
    }
}

// ------------------------------------------------------------------
// Settings Modal, Tabs, Diagnostics & Report a Bug
function switchSettingsTab(tabName) {
    document.querySelectorAll('.settings-tab').forEach((btn) => {
        const active = btn.getAttribute('data-tab') === tabName;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-selected', String(active));
    });
    document.querySelectorAll('.settings-tab-panel').forEach((panel) => {
        panel.classList.toggle('active', panel.id === `tabPanel-${tabName}`);
    });
}

async function loadAudioDevices() {
    const sel = document.getElementById('audioDeviceSelect');
    if (!sel) return;
    try {
        const data = await apiJson('/api/audio/devices');
        sel.innerHTML = '';
        (data.devices || []).forEach((d) => {
            const opt = document.createElement('option');
            opt.value = d.id;
            opt.textContent = d.name;
            sel.appendChild(opt);
        });
        sel.value = appConfig.audio_device || 'default';
    } catch (_) {}
}

function toggleAudioChime() {
    const next = !(appConfig.audio_chime !== false);
    appConfig.audio_chime = next;
    const btn = document.getElementById('audioChimeToggle');
    if (btn) {
        btn.classList.toggle('active', next);
        btn.innerText = next ? 'ON' : 'OFF';
    }
    persistConfig({ audio_chime: next });
}

async function resetFloatingOverlayPosition() {
    await persistConfig({ pill_x: null, pill_y: null, overlay_enabled: true });
    try {
        await apiJson('/api/overlay/toggle', {
            method: 'POST',
            body: JSON.stringify({ visible: 'reset' }),
        });
    } catch (_) {}
    setStatus('Floating Mic position reset.', true);
    setTimeout(() => setStatus('Ready', false), 2000);
}

async function openDataFolder() {
    try {
        await apiJson('/api/data/open-folder', { method: 'POST', body: '{}' });
    } catch (err) {
        setStatus(err.message, true);
    }
}

function exportCurrentSession(format) {
    const sess = sessions.find((s) => s.id === currentSessionId);
    if (!sess) {
        setStatus('No session open to export.', true);
        return;
    }
    const text = Array.from(document.querySelectorAll('.chat-content'))
        .map((el) => extractCleanText(el))
        .filter(Boolean)
        .join('\n\n');
    const body = format === 'md' ? `# ${sess.title}\n\n${text}\n` : `${text}\n`;
    const blob = new Blob([body], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(sess.title || 'dictation').replace(/[^a-zA-Z0-9_-]+/g, '_')}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
}

async function clearAllHistory() {
    const ok = await showConfirmDialog({
        title: 'Clear All History',
        message: 'Permanently delete ALL saved dictation sessions from this computer?',
        confirmText: 'Clear All',
        danger: true,
    });
    if (!ok) return;
    await apiJson('/api/sessions', { method: 'DELETE' });
    sessions = [];
    currentSessionId = null;
    editor.innerHTML = '';
    updateEmptyState();
    renderSidebar();
    closeSettings();
}

async function resetAppSettings() {
    const ok = await showConfirmDialog({
        title: 'Reset Settings',
        message: 'Reset theme, fonts, languages, and Floating Mic position back to defaults? Your saved API key and history will stay safe.',
        confirmText: 'Reset',
        danger: true,
    });
    if (!ok) return;
    appConfig = await apiJson('/api/config/reset', {
        method: 'POST',
        body: JSON.stringify({ clear_api_key: false }),
    });
    applyTheme(appConfig.theme);
    applyUiLanguage(appConfig.ui_language);
    updateModePill();
    updatePolishPill();
    closeSettings();
}

async function deleteBlock(blockId) {
    const ok = await showConfirmDialog({
        title: 'Delete Paragraph',
        message: 'Are you sure you want to delete this paragraph?',
        confirmText: 'Delete',
        danger: true,
    });
    if (!ok) return;
    const block = document.getElementById(blockId);
    if (block) {
        const htmlSnap = block.outerHTML;
        const parent = block.parentElement;
        const nextSibling = block.nextSibling;
        block.remove();
        saveEditorContent();
        if (typeof window.showUndoToast === 'function' && parent) {
            window.showUndoToast('Paragraph deleted.', () => {
                const holder = document.createElement('div');
                holder.innerHTML = typeof window.vxSanitizeSessionHtml === 'function'
                    ? window.vxSanitizeSessionHtml(htmlSnap)
                    : htmlSnap;
                const restored = holder.firstElementChild;
                if (restored) {
                    if (nextSibling && nextSibling.parentElement === parent) {
                        parent.insertBefore(restored, nextSibling);
                    } else {
                        parent.appendChild(restored);
                    }
                    saveEditorContent();
                }
            });
        }
    }
}

function getSelectedBlocks() {
    const blocks = [];
    document.querySelectorAll('.para-checkbox').forEach((chk) => {
        if (chk.checked) {
            const blockId = chk.id.replace('chk-', '');
            const el = document.getElementById(blockId);
            if (el) blocks.push(el);
        }
    });
    return blocks;
}

async function copyDebugInfo() {
    try {
        const data = await apiJson('/api/diagnostics');
        const ok = await copyTextReliable(data.report || '');
        setStatus(ok ? 'Debug info copied!' : 'Copy failed', true);
        setTimeout(() => setStatus('Ready', false), 2200);
    } catch (err) {
        setStatus(`Copy failed: ${err.message}`, true);
    }
}

function export7DayLogs() {
    window.location.href = '/api/diagnostics/logs';
}

async function reportBug() {
    try {
        const data = await apiJson('/api/diagnostics');
        if (data.report) {
            await copyTextReliable(data.report);
        }
        if (data.mailto) {
            await fetch(`/api/open?url=${encodeURIComponent(data.mailto)}`);
            setStatus('Opening email client (full 7-day logs copied)...', true);
            setTimeout(() => setStatus('Ready', false), 3000);
        }
    } catch (err) {
        setStatus(`Could not open mail client: ${err.message}`, true);
    }
}

function initBrowserFloatingBridge() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return;
    let bridgeRec = null;
    let bridgeCollected = [];
    let bridgeActive = false;

    const sendEvent = (type, text = '') => {
        fetch('/api/browser-bridge/event', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ type, text }),
        }).catch(() => {});
    };

    const es = new EventSource('/api/browser-bridge/commands');
    es.addEventListener('command', async (ev) => {
        let cmd = '';
        try {
            cmd = JSON.parse(ev.data).cmd || '';
        } catch (_) {
            return;
        }
        if (cmd === 'start' && !bridgeActive) {
            bridgeActive = true;
            bridgeCollected = [];
            bridgeRec = new SpeechRec();
            bridgeRec.lang = (document.getElementById('inputLanguage') || {}).value || 'ur-PK';
            bridgeRec.interimResults = true;
            bridgeRec.continuous = true;
            bridgeRec.onresult = (event) => {
                let interim = '';
                for (let i = event.resultIndex; i < event.results.length; i++) {
                    const t = (event.results[i][0] && event.results[i][0].transcript) || '';
                    if (event.results[i].isFinal) {
                        const clean = t.trim();
                        if (clean) {
                            bridgeCollected.push(clean);
                            sendEvent('final', clean);
                        }
                    } else {
                        interim += t;
                    }
                }
                if (interim.trim()) sendEvent('interim', interim.trim());
            };
            bridgeRec.onerror = (e) => {
                if (e.error !== 'no-speech') sendEvent('error', e.error);
            };
            bridgeRec.onend = async () => {
                if (!bridgeActive) return;
                bridgeActive = false;
                let full = bridgeCollected.join(' ').trim();
                const target = (document.getElementById('targetLanguage') || {}).value || 'none';
                const source = (document.getElementById('inputLanguage') || {}).value || 'ur-PK';
                if (full && target !== 'none' && typeof translateBrowserMode === 'function') {
                    try {
                        full = await translateBrowserMode(full, source.split('-')[0], target);
                    } catch (_) {}
                }
                sendEvent('done', full);
            };
            try {
                bridgeRec.start();
            } catch (err) {
                bridgeActive = false;
                sendEvent('error', err.message || 'start_failed');
            }
        } else if (cmd === 'stop' && bridgeRec && bridgeActive) {
            try {
                bridgeRec.stop();
            } catch (_) {
                bridgeActive = false;
                sendEvent('done', bridgeCollected.join(' ').trim());
            }
        }
    });
}

function showInfoModal(title, message) {
    showConfirmDialog({ title, message, confirmText: 'OK', danger: false });
}

let latestUpdateInfo = null;

function toggleAutostart() {
    const next = !appConfig.autostart;
    appConfig.autostart = next;
    const btn = document.getElementById('autostartToggle');
    if (btn) {
        btn.classList.toggle('active', next);
        btn.innerText = next ? 'ON' : 'OFF';
    }
    persistConfig({ autostart: next });
}

function toggleAutoUpdates() {
    const next = !(appConfig.auto_check_updates !== false);
    appConfig.auto_check_updates = next;
    const btn = document.getElementById('autoUpdatesToggle');
    if (btn) {
        btn.classList.toggle('active', next);
        btn.innerText = next ? 'ON' : 'OFF';
    }
    persistConfig({ auto_check_updates: next });
}

function toggleSaveFloatingHistory() {
    const next = !(appConfig.save_floating_history !== false);
    appConfig.save_floating_history = next;
    const btn = document.getElementById('saveFloatingHistoryToggle');
    if (btn) {
        btn.classList.toggle('active', next);
        btn.innerText = next ? 'ON' : 'OFF';
    }
    persistConfig({ save_floating_history: next });
}

async function saveCustomDictionary() {
    const box = document.getElementById('customDictionaryInput');
    if (!box) return;
    const terms = box.value
        .replace(/\n/g, ',')
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);
    await persistConfig({ custom_dictionary: terms });
    setStatus(`Custom dictionary saved (${terms.length} terms).`, true);
    setTimeout(() => setStatus('Ready', false), 2200);
}

async function loadIbusStatus() {
    if ((appConfig.platform || 'linux') !== 'linux') return;
    const el = document.getElementById('ibusStatusText');
    const btn = document.getElementById('enableIbusBtn');
    if (!el) return;
    try {
        const st = await apiJson('/api/ibus/status');
        if (!st.ibus_installed) {
            el.textContent = 'IBus not detected on this system (Clipboard fallback active).';
            if (btn) btn.disabled = true;
        } else if (st.ready) {
            el.textContent = 'Ready — Direct live typing at cursor is enabled (zero Ctrl+V).';
            if (btn) btn.textContent = 'Re-check IBus';
        } else if (!st.engine_registered) {
            el.textContent = 'Engine cache needs refresh. Click Enable Direct Typing.';
        } else {
            el.textContent = 'Not yet added to GNOME Input Sources. Click Enable Direct Typing.';
        }
    } catch (_) {
        el.textContent = 'Could not read IBus status.';
    }
}

async function enableIbusDirectTyping() {
    const el = document.getElementById('ibusStatusText');
    if (el) el.textContent = 'Configuring IBus direct typing...';
    try {
        const res = await apiJson('/api/ibus/enable', { method: 'POST', body: '{}' });
        if (el) el.textContent = res.message || 'Direct cursor typing enabled.';
        await loadIbusStatus();
    } catch (err) {
        if (el) el.textContent = err.message || 'Could not enable IBus.';
    }
}

async function loadHotkeyStatus() {
    const el = document.getElementById('hotkeyStatusText');
    if (!el) return;
    const plat = appConfig.platform || 'linux';
    try {
        const st = await apiJson('/api/hotkey/status');
        if (plat === 'windows') {
            el.textContent = st.installed
                ? `Active on Windows (${st.binding || '<Control><Alt>v'}) — toggles Floating Mic anywhere.`
                : 'Click Apply Shortcut to register a Windows global hotkey.';
        } else if (plat === 'macos') {
            el.textContent = 'Use the Floating Mic HUD or Menu Bar icon to toggle dictation on macOS.';
        } else if (!st.supported) {
            el.textContent = 'GNOME gsettings unavailable on this desktop.';
        } else if (st.installed) {
            el.textContent = `Active (${st.binding || '<Control><Alt>v'}) — toggles Floating Mic anywhere.`;
        } else {
            el.textContent = 'Not configured yet. Press keys and click Apply Shortcut.';
        }
    } catch (_) {
        el.textContent = 'Could not read shortcut status.';
    }
}

function formatGnomeAccelerator(e) {
    const modKeys = new Set(['Control', 'Shift', 'Alt', 'Meta', 'Super', 'OS']);
    if (modKeys.has(e.key)) return '';
    let mods = '';
    if (e.ctrlKey) mods += '<Control>';
    if (e.altKey) mods += '<Alt>';
    if (e.shiftKey) mods += '<Shift>';
    if (e.metaKey) mods += '<Super>';
    if (!mods) return '';
    let key = e.key;
    if (key === ' ') key = 'space';
    else if (key.length === 1) key = key.toLowerCase();
    else key = key.replace(/[^a-zA-Z0-9_]/g, '');
    return key ? `${mods}${key}` : '';
}

function bindHotkeyRecorder() {
    const input = document.getElementById('hotkeyInput');
    if (!input || input.dataset.bound === '1') return;
    input.dataset.bound = '1';
    input.addEventListener('keydown', (e) => {
        e.preventDefault();
        e.stopPropagation();
        const accel = formatGnomeAccelerator(e);
        if (accel) {
            input.value = accel;
            const status = document.getElementById('hotkeyStatusText');
            if (status) status.textContent = `Captured: ${accel} — click Apply Shortcut to save.`;
        }
    });
}

async function installGlobalHotkey() {
    const el = document.getElementById('hotkeyStatusText');
    const input = document.getElementById('hotkeyInput');
    const binding = (input && input.value.trim()) || '<Control><Alt>v';
    if (el) el.textContent = `Registering ${binding} shortcut...`;
    try {
        const res = await apiJson('/api/hotkey/install', {
            method: 'POST',
            body: JSON.stringify({ binding }),
        });
        appConfig.global_hotkey = binding;
        if (el) el.textContent = res.message || `Global shortcut installed (${binding}).`;
        await loadHotkeyStatus();
    } catch (err) {
        if (el) el.textContent = err.message || 'Could not register shortcut.';
    }
}

function showUpdateBanner(info) {
    const banner = document.getElementById('updateBanner');
    const txt = document.getElementById('updateBannerText');
    if (!banner || !txt || !info || !info.update_available) return;
    txt.textContent = `New stable version v${info.latest_version} is available (current: v${info.current_version}).`;
    banner.style.display = 'flex';
}

function openUpdateReleasePage() {
    const url = (latestUpdateInfo && latestUpdateInfo.release_url) || 'https://github.com/vespronix/vx-voice-input/releases';
    fetch(`/api/open?url=${encodeURIComponent(url)}`).catch(() => {
        window.open(url, '_blank', 'noopener,noreferrer');
    });
}

async function dismissUpdateBanner() {
    const banner = document.getElementById('updateBanner');
    if (banner) banner.style.display = 'none';
    if (latestUpdateInfo && latestUpdateInfo.latest_version) {
        appConfig.dismissed_update_version = latestUpdateInfo.latest_version;
        try {
            await apiJson('/api/updates/dismiss', {
                method: 'POST',
                body: JSON.stringify({ version: latestUpdateInfo.latest_version }),
            });
        } catch (_) {}
    }
}

async function checkForUpdates(force = false) {
    const statusEl = document.getElementById('updateStatusText');
    if (force && statusEl) statusEl.textContent = 'Checking GitHub Releases...';
    try {
        const info = await apiJson(`/api/updates/check${force ? '?force=1' : ''}`);
        latestUpdateInfo = info;
        if (info.update_available) {
            if (force || !info.dismissed) {
                showUpdateBanner(info);
            }
            if (statusEl) {
                statusEl.textContent = `Update available: v${info.latest_version} (you have v${info.current_version}).`;
            }
        } else if (info.error) {
            if (statusEl && force) statusEl.textContent = `Update check: ${info.error}`;
        } else if (force && statusEl) {
            statusEl.textContent = `You are up to date (v${info.current_version}).`;
        }
    } catch (_) {
        if (force && statusEl) statusEl.textContent = 'Unable to check for updates right now.';
    }
}

function manualCheckForUpdates() {
    checkForUpdates(true);
}

function applyPlatformUi() {
    const plat = appConfig.platform || 'linux';
    const safariCard = document.getElementById('subcardSafari');
    if (safariCard) {
        safariCard.style.display = plat === 'macos' ? '' : 'none';
    }
    const ibusRow = document.getElementById('ibusSettingsRow');
    if (ibusRow) {
        ibusRow.style.display = plat === 'linux' ? '' : 'none';
    }

    const injSel = document.getElementById('injectionModeSelect');
    if (injSel) {
        const currentVal = appConfig.injection_mode || 'auto';
        if (plat === 'windows') {
            injSel.innerHTML =
                '<option value="auto">Auto (Win32 Direct Unicode, then Clipboard)</option>' +
                '<option value="clipboard">Clipboard Copy Only</option>';
            injSel.value = currentVal === 'clipboard' ? 'clipboard' : 'auto';
        } else if (plat === 'macos') {
            injSel.innerHTML =
                '<option value="auto">Auto (Accessibility Paste + Clipboard Restore)</option>' +
                '<option value="clipboard">Clipboard Copy Only</option>';
            injSel.value = currentVal === 'clipboard' ? 'clipboard' : 'auto';
        } else {
            injSel.innerHTML =
                '<option value="auto">Auto (IBus IME, then Clipboard Restore)</option>' +
                '<option value="ibus">Official IBus Direct IME Only</option>' +
                '<option value="clipboard">Clipboard Restore Fallback</option>';
            injSel.value = ['auto', 'ibus', 'clipboard'].includes(currentVal) ? currentVal : 'auto';
        }
    }

    const keyHint = document.getElementById('apiKeySavedHint');
    if (keyHint && !appConfig.has_api_key) {
        if (plat === 'windows') {
            keyHint.textContent = 'Stored locally encrypted via Windows DPAPI.';
        } else if (plat === 'macos') {
            keyHint.textContent = 'Stored locally in macOS Keychain with 0600 fallback.';
        } else {
            keyHint.textContent = 'Stored locally via OS Keyring (libsecret) with 0600 fallback.';
        }
    }

    const hkBtn = document.getElementById('installHotkeyBtn');
    const hkInput = document.getElementById('hotkeyInput');
    if (plat === 'macos') {
        if (hkBtn) hkBtn.style.display = 'none';
        if (hkInput) hkInput.style.display = 'none';
    } else {
        if (hkBtn) {
            hkBtn.style.display = '';
            hkBtn.disabled = false;
        }
        if (hkInput) {
            hkInput.style.display = '';
            hkInput.disabled = false;
        }
    }
}

let _micTestTimer = null;

function stopMicTest() {
    if (_micTestTimer) {
        clearInterval(_micTestTimer);
        _micTestTimer = null;
    }
    const btn = document.getElementById('testMicBtn');
    const fill = document.getElementById('micMeterFill');
    if (btn) btn.innerText = vxT(appConfig.ui_language || 'en', 'test_mic');
    if (fill) fill.style.width = '0%';
}

function toggleMicTest() {
    if (_micTestTimer) {
        stopMicTest();
        return;
    }
    const btn = document.getElementById('testMicBtn');
    const fill = document.getElementById('micMeterFill');
    if (btn) btn.innerText = vxT(appConfig.ui_language || 'en', 'stop_test');
    const poll = async () => {
        try {
            const dev = encodeURIComponent(appConfig.audio_device || 'default');
            const res = await apiJson(`/api/audio/level?device=${dev}`);
            if (fill && res && typeof res.level === 'number') {
                fill.style.width = `${Math.max(0, Math.min(100, res.level))}%`;
            }
        } catch (_) {}
    };
    poll();
    _micTestTimer = setInterval(poll, 180);
}

async function toggleVoiceCommands() {
    const next = appConfig.voice_commands === false;
    await persistConfig({ voice_commands: next });
    const btn = document.getElementById('voiceCommandsToggle');
    if (btn) {
        btn.classList.toggle('active', next);
        btn.innerText = next ? 'ON' : 'OFF';
    }
}

async function exportAllBackupJson() {
    try {
        const res = await fetch('/api/backup/export');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'vx-voice-input-backup.json';
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        setStatus('Full backup exported.', false);
    } catch (err) {
        setStatus(`Backup export failed: ${err.message}`, true);
    }
}

function triggerImportBackupJson() {
    const inp = document.getElementById('backupImportFileInput');
    if (inp) inp.click();
}

async function handleImportBackupFile(inputEl) {
    const file = inputEl && inputEl.files && inputEl.files[0];
    if (!file) return;
    try {
        const text = await file.text();
        const parsed = JSON.parse(text);
        const list = Array.isArray(parsed) ? parsed : (parsed.sessions || []);
        const res = await apiJson('/api/backup/import', {
            method: 'POST',
            body: JSON.stringify({ sessions: list }),
        });
        sessions = res.sessions || sessions;
        renderSidebar();
        setStatus(`Imported ${res.imported || 0} sessions.`, false);
    } catch (err) {
        setStatus(`Backup import failed: ${err.message}`, true);
    } finally {
        inputEl.value = '';
    }
}

function openSettings() {
    applyPlatformUi();
    loadAudioDevices();
    loadIbusStatus();
    loadHotkeyStatus();
    bindHotkeyRecorder();
    const hkInput = document.getElementById('hotkeyInput');
    if (hkInput) hkInput.value = appConfig.global_hotkey || '<Control><Alt>space';
    const silSel = document.getElementById('silenceTimeoutSelect');
    if (silSel) silSel.value = String(appConfig.silence_timeout_sec !== undefined ? appConfig.silence_timeout_sec : 60);
    const vcBtn = document.getElementById('voiceCommandsToggle');
    if (vcBtn) {
        const on = appConfig.voice_commands !== false;
        vcBtn.classList.toggle('active', on);
        vcBtn.innerText = on ? 'ON' : 'OFF';
    }
    const chimeBtn = document.getElementById('audioChimeToggle');
    if (chimeBtn) {
        const on = appConfig.audio_chime !== false;
        chimeBtn.classList.toggle('active', on);
        chimeBtn.innerText = on ? 'ON' : 'OFF';
    }
    const autoBtn = document.getElementById('autostartToggle');
    if (autoBtn) {
        const on = appConfig.autostart !== false;
        autoBtn.classList.toggle('active', on);
        autoBtn.innerText = on ? 'ON' : 'OFF';
    }
    const updBtn = document.getElementById('autoUpdatesToggle');
    if (updBtn) {
        const on = appConfig.auto_check_updates !== false;
        updBtn.classList.toggle('active', on);
        updBtn.innerText = on ? 'ON' : 'OFF';
    }
    const saveHistBtn = document.getElementById('saveFloatingHistoryToggle');
    if (saveHistBtn) {
        const on = appConfig.save_floating_history !== false;
        saveHistBtn.classList.toggle('active', on);
        saveHistBtn.innerText = on ? 'ON' : 'OFF';
    }
    const dictBox = document.getElementById('customDictionaryInput');
    if (dictBox) {
        const terms = Array.isArray(appConfig.custom_dictionary) ? appConfig.custom_dictionary : [];
        dictBox.value = terms.join(', ');
    }
    setupInlineView.style.display = 'none';
    editorWorkspace.style.display = 'none';
    const settingsView = document.getElementById('settingsInlineView');
    if (settingsView) settingsView.style.display = 'flex';
}

function closeSettings() {
    stopMicTest();
    const settingsView = document.getElementById('settingsInlineView');
    if (settingsView) settingsView.style.display = 'none';
    if (setupInlineView.style.display === 'none') {
        editorWorkspace.style.display = 'flex';
    }
}

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && selectionMode) {
        toggleSelectionMode();
    }
});

// ------------------------------------------------------------------
// Initialization
// ------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', async () => {
    if (IS_FILE_PROTOCOL) {
        const banner = document.getElementById('fileProtocolBanner');
        if (banner) banner.style.display = 'block';
        updateEmptyState();
        openSetupView();
        return;
    }

    try {
        appConfig = await apiJson('/api/config');
    } catch (err) {
        console.error('Failed to load config:', err);
    }

    applyPlatformUi();
    applyTheme(appConfig.theme || 'dark');
    applyUiLanguage(appConfig.ui_language || 'en');
    if (appConfig.sidebar_collapsed) {
        document.getElementById('sidebar').classList.add('collapsed');
    }
    editor.style.fontSize = `${appConfig.font_size || 16}px`;

    const inputSel = document.getElementById('inputLanguage');
    const targetSel = document.getElementById('targetLanguage');
    await loadLanguageCatalog();
    inputSel.addEventListener('change', () => {
        const p = getFontProfile(inputSel.value);
        if (p) ensureGoogleFontLoaded(p.google_font);
        persistConfig({ input_language: inputSel.value });
    });
    targetSel.addEventListener('change', () => {
        if (targetSel.value !== 'none') {
            const p = getFontProfile(targetSel.value);
            if (p) ensureGoogleFontLoaded(p.google_font);
        }
        persistConfig({ target_language: targetSel.value });
    });

    updateModePill();
    updatePolishPill();
    await migrateLegacySessionsIfPresent();
    await loadSessionsFromServer();

    if (sessions.length > 0) {
        openSession(sessions[0].id);
    } else {
        updateEmptyState();
    }

    if (!appConfig.setup_completed && HOST_CONTEXT === 'native') {
        openSetupView();
    }

    document.querySelectorAll('.ext-link').forEach((link) => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            fetch(`/api/open?url=${encodeURIComponent(link.href)}`).catch(() => {
                window.open(link.href, '_blank', 'noopener,noreferrer');
            });
        });
    });

    if (HOST_CONTEXT === 'browser') {
        initBrowserFloatingBridge();
    }

    setInterval(() => {
        fetch('/api/heartbeat').catch(() => {});
    }, 3000);

    if (appConfig.auto_check_updates !== false) {
        setTimeout(() => checkForUpdates(false), 3000);
    }
});
