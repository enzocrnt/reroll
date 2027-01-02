/* Shared helpers: talking to Python, messages, dates and media addresses. */

import { animatePage } from './motion.js';

export const $ = id => document.getElementById(id);

export const app = {
    state: {},
    preferences: {},
    calendar: {},       // { '2024-01-31': number of files }
    postedDays: new Set(),
    scan: { running: false, checked: 0, error: '' },
};

const DEFAULT_OPTIONS = {
    periods: ['range', 'month', 'year'], spread: true, oldest: false, includePosted: false, preview: true, dates: true,
};
export const options = () => ({ ...DEFAULT_OPTIONS, ...app.preferences.options });

export async function call(name, ...args) {
    const response = await eel[name](...args)();
    if (!response.ok) throw new Error(response.error);
    return response.data;
}

/** Remember a choice. Python stores it, because the app's address changes every time it starts. */
export async function remember(changes) {
    Object.assign(app.preferences, changes);
    await call('save_preferences', app.preferences);
}

export function toast(message) {
    const element = $('toast');
    element.textContent = message;
    element.classList.add('visible');
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => element.classList.remove('visible'), 5000);
}

/** Wrap an event handler so failures are always shown to the user. */
export const handle = action => async (...args) => {
    try {
        await action(...args);
    } catch (error) {
        console.error(error);
        toast(error.message || 'The app stopped responding. Restart it and try again.');
    }
};

export const on = (id, event, action) => $(id).addEventListener(event, handle(action));

export function confirmAction(title, text, button) {
    const dialog = $('confirmDialog');
    $('confirmTitle').textContent = title;
    $('confirmText').textContent = text;
    $('confirmButton').textContent = button;
    dialog.returnValue = '';
    dialog.showModal();
    return new Promise(resolve =>
        dialog.addEventListener('close', () => resolve(dialog.returnValue === 'confirm'), { once: true }));
}

/** Create an element: el('button', { className: 'x', onclick: f }, 'text', child). */
export function el(tag, properties = {}, ...children) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(properties)) {
        if (name.startsWith('aria-') || name.startsWith('data-') || name === 'role') element.setAttribute(name, value);
        else element[name] = value;
    }
    element.append(...children);
    return element;
}

export function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
    svg.setAttribute('class', 'icon');
    svg.setAttribute('aria-hidden', 'true');
    use.setAttribute('href', `#i-${name}`);
    svg.append(use);
    return svg;
}

export const files = count => `${count.toLocaleString()} ${count === 1 ? 'file' : 'files'}`;
export const pad = value => String(value).padStart(2, '0');

export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
    'September', 'October', 'November', 'December'];
export const SHORT_MONTHS = ['Jan.', 'Feb.', 'Mar.', 'Apr.', 'May', 'Jun.', 'Jul.', 'Aug.', 'Sept.', 'Oct.', 'Nov.', 'Dec.'];

export const SHAPES = [['square', 'Square', 1], ['portrait', '4:5', 0.8], ['landscape', 'Wide', 16 / 9], ['original', 'Original', null]];
export const shapeName = shape => SHAPES.find(([id]) => id === shape)?.[1] || "Instagram's choice";

/** Where to load a file from. `size` is thumbnail, preview or media. The online demo replaces this. */
export function fileUrl(size, item) {
    if (window.demoFileUrl) return window.demoFileUrl(size, item);
    return item.batch ? `batch/${size}/${item.batch}/${encodeURIComponent(item.stored)}` : `${size}/${item.id}`;
}

/** A batch's files, ready for tiles and the preview. */
export const batchItems = batch =>
    batch.media.map(media => ({ ...media, batch: batch.key, stored: media.name }));

/** A square photo or video that explains itself when it can't be shown. Pass `alt` when no text beside it names it. */
export function thumbnail(item, alt = '') {
    const video = item.kind === 'video';
    const media = video
        ? el('video', { muted: true, loop: true, playsInline: true, preload: 'metadata', src: fileUrl('media', item) })
        : el('img', { alt, draggable: false, decoding: 'sync', src: fileUrl('thumbnail', item) });
    media.addEventListener('error', () => {
        media.replaceWith(el('span', { className: 'unavailable' }, `No preview: ${item.name}`));
        document.dispatchEvent(new CustomEvent('file-missing'));
    });
    return media;
}

export function fillSelect(select, choices, value) {
    select.replaceChildren(...choices.map(([id, label]) => new Option(label, id)));
    select.value = value;
}

export function closeOnOutsideClick(dialog) {
    dialog.addEventListener('mousedown', event => { if (event.target === dialog) dialog.close(); });
}

/* Pages. Each one registers { enter, leave }; leave() can return false to stay. */

export const pages = {};
let currentPage = '';

export async function showPage(name, ...details) {
    if (currentPage && await pages[currentPage].leave?.(name) === false) return false;
    const from = currentPage;
    currentPage = name;
    for (const page of document.querySelectorAll('[data-page]')) page.hidden = page.dataset.page !== name;
    for (const button of document.querySelectorAll('[data-go]')) {
        if (button.dataset.go === name) button.setAttribute('aria-current', 'page');
        else button.removeAttribute('aria-current');
    }
    window.scrollTo(0, 0);
    if (from && from !== name) animatePage(document.querySelector(`[data-page="${name}"]`));
    await pages[name].enter?.(...details);
    return true;
}

export const isShowing = name => currentPage === name;
