// VX Voice Input — In-app keyboard shortcuts & help dialog (WCAG 2.2 AA / ISO 9241)
(function () {
    function isTypingTarget(el) {
        if (!el) return false;
        const tag = (el.tagName || '').toUpperCase();
        return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable;
    }

    window.showKeyboardShortcutsHelp = function showKeyboardShortcutsHelp() {
        if (typeof window.showInfoModal !== 'function') return;
        const text = [
            'Ctrl + Alt + Space  —  Start / Stop Floating Mic (Global Toggle)',
            'Ctrl + N            —  New Dictation Session',
            'Ctrl + F            —  Search Sessions',
            'Ctrl + Shift + C    —  Copy Current Session',
            'Escape              —  Close Dialog / Exit Settings / Cancel Selection',
            '? or Ctrl + /       —  Show This Shortcuts Guide',
        ].join('\n');
        window.showInfoModal('Keyboard Shortcuts', text);
    };

    document.addEventListener('keydown', (e) => {
        const key = (e.key || '').toLowerCase();
        const mod = e.ctrlKey || e.metaKey;

        if (key === 'escape') {
            const dlg = document.getElementById('appDialogModal');
            if (dlg && dlg.classList.contains('active')) {
                const cancelBtn = document.getElementById('appDialogCancelBtn');
                if (cancelBtn) cancelBtn.click();
                return;
            }
            const settingsView = document.getElementById('settingsInlineView');
            if (settingsView && settingsView.style.display !== 'none' && typeof window.closeSettings === 'function') {
                window.closeSettings();
                return;
            }
            if (typeof window.isSelectionMode !== 'undefined' && window.isSelectionMode && typeof window.exitSelectionMode === 'function') {
                window.exitSelectionMode();
            }
            return;
        }

        if (mod && key === 'n' && !e.shiftKey) {
            e.preventDefault();
            if (typeof window.createNewSession === 'function') window.createNewSession();
            return;
        }

        if (mod && key === 'f' && !e.shiftKey) {
            const search = document.getElementById('sessionSearchInput');
            if (search) {
                e.preventDefault();
                search.focus();
                search.select();
            }
            return;
        }

        if (mod && e.shiftKey && key === 'c' && !isTypingTarget(document.activeElement)) {
            e.preventDefault();
            if (typeof window.copyCurrentSession === 'function') window.copyCurrentSession();
            return;
        }

        if ((key === '?' || (mod && key === '/')) && !isTypingTarget(document.activeElement)) {
            e.preventDefault();
            window.showKeyboardShortcutsHelp();
        }
    });
})();
