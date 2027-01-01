// VX Voice Input — Accessible screen-reader announcer & 5-second Undo Delete Toast (ISO 9241-110)
(function () {
    let undoTimer = null;
    let undoCallback = null;

    window.announceSr = function announceSr(message) {
        const el = document.getElementById('srAnnouncer');
        if (!el) return;
        el.textContent = '';
        setTimeout(() => {
            el.textContent = String(message || '');
        }, 20);
    };

    window.hideUndoToast = function hideUndoToast() {
        const toast = document.getElementById('undoToast');
        if (toast) toast.classList.remove('visible');
        if (undoTimer) {
            clearTimeout(undoTimer);
            undoTimer = null;
        }
        undoCallback = null;
    };

    window.showUndoToast = function showUndoToast(message, onUndo, durationMs = 5000) {
        const toast = document.getElementById('undoToast');
        const msgEl = document.getElementById('undoToastMsg');
        const btn = document.getElementById('undoToastBtn');
        if (!toast || !msgEl || !btn) return;
        if (undoTimer) clearTimeout(undoTimer);
        undoCallback = typeof onUndo === 'function' ? onUndo : null;
        msgEl.textContent = String(message || 'Item deleted.');
        btn.onclick = () => {
            const cb = undoCallback;
            window.hideUndoToast();
            if (cb) cb();
        };
        toast.classList.add('visible');
        window.announceSr(message);
        undoTimer = setTimeout(() => {
            window.hideUndoToast();
        }, durationMs);
    };
})();
