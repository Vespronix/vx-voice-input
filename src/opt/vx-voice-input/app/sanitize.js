// VX Voice Input — Strict allow-list HTML sanitizer (OWASP XSS defense)
(function () {
    const ALLOWED_TAGS = new Set([
        'DIV', 'SPAN', 'P', 'BR', 'B', 'I', 'STRONG', 'EM',
        'INPUT', 'BUTTON', 'SVG', 'PATH',
    ]);
    const STRIP_WITH_CONTENT = new Set([
        'SCRIPT', 'IFRAME', 'OBJECT', 'EMBED', 'STYLE', 'LINK', 'META', 'TEMPLATE',
    ]);
    const ALLOWED_ATTRS = new Set([
        'class', 'id', 'dir', 'lang', 'type', 'title', 'aria-label', 'aria-hidden',
        'role', 'checked', 'value', 'viewbox', 'd', 'fill', 'stroke', 'stroke-width',
        'style', 'tabindex',
    ]);
    const SAFE_STYLE_PROPS = new Set([
        'display', 'color', 'background', 'background-color', 'font-family',
        'font-size', 'font-style', 'font-weight', 'line-height', 'direction',
        'text-align', 'margin', 'padding', 'gap', 'align-items', 'justify-content',
    ]);

    function sanitizeStyle(raw) {
        const out = [];
        String(raw || '').split(';').forEach((decl) => {
            const idx = decl.indexOf(':');
            if (idx <= 0) return;
            const prop = decl.slice(0, idx).trim().toLowerCase();
            const val = decl.slice(idx + 1).trim();
            if (!SAFE_STYLE_PROPS.has(prop)) return;
            if (/url\s*\(|expression\s*\(|javascript:/i.test(val)) return;
            out.push(`${prop}: ${val}`);
        });
        return out.join('; ');
    }

    function cleanNode(node) {
        const children = Array.from(node.childNodes || []);
        for (const child of children) {
            if (child.nodeType === Node.COMMENT_NODE) {
                child.remove();
                continue;
            }
            if (child.nodeType !== Node.ELEMENT_NODE) continue;
            const tag = (child.tagName || '').toUpperCase();
            if (STRIP_WITH_CONTENT.has(tag)) {
                child.remove();
                continue;
            }
            if (!ALLOWED_TAGS.has(tag)) {
                const frag = document.createDocumentFragment();
                while (child.firstChild) frag.appendChild(child.firstChild);
                child.replaceWith(frag);
                continue;
            }
            for (const attr of Array.from(child.attributes || [])) {
                const name = attr.name.toLowerCase();
                if (name.startsWith('on')) {
                    child.removeAttribute(attr.name);
                    continue;
                }
                if (!ALLOWED_ATTRS.has(name) && !name.startsWith('data-')) {
                    child.removeAttribute(attr.name);
                    continue;
                }
                if (name === 'style') {
                    const cleaned = sanitizeStyle(attr.value);
                    if (cleaned) child.setAttribute('style', cleaned);
                    else child.removeAttribute('style');
                } else if (/^\s*(javascript|data|vbscript):/i.test(attr.value || '')) {
                    child.removeAttribute(attr.name);
                }
            }
            cleanNode(child);
        }
    }

    window.vxSanitizeSessionHtml = function vxSanitizeSessionHtml(html) {
        const raw = String(html || '');
        if (!raw) return '';
        try {
            const parser = new DOMParser();
            const doc = parser.parseFromString(`<div>${raw}</div>`, 'text/html');
            const wrapper = doc.body.firstElementChild;
            if (!wrapper) return '';
            cleanNode(wrapper);
            return wrapper.innerHTML;
        } catch (_) {
            const div = document.createElement('div');
            div.textContent = raw;
            return div.innerHTML;
        }
    };
})();
