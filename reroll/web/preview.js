/* The Instagram-style carousel, and the large view of one photo. */

import { $, SHAPES, app, el, fileUrl, icon } from './common.js';

const LIMITS = [0.8, 1.91];  // The tallest and widest shapes Instagram shows.

const username = () => app.preferences.username || 'your_account';

export function largeMedia(item, playing) {
    if (item.kind === 'video') {
        const video = el('video', { muted: true, loop: true, playsInline: true, src: fileUrl('media', item) });
        if (playing) video.play().catch(() => {});
        return video;
    }
    const image = el('img', { alt: item.name, draggable: false, src: fileUrl('preview', item) });
    image.addEventListener('error', () =>
        image.replaceWith(el('span', { className: 'unavailable' }, `No preview: ${item.name}`)));
    return image;
}

export function captionNodes(text) {
    return text.split(/([#@][\p{L}\p{N}_.]+)/u)
        .map((part, index) => (index % 2 ? el('span', { className: 'link' }, part) : part));
}

/** Build a preview inside `container`. `onShape` is called when a shape is chosen; without it, there's no choice. */
export function createPreview(container, onShape = null) {
    let items = [];
    let at = 0;
    let shape = null;

    const slides = el('div', { className: 'slides' });
    const counter = el('span', { className: 'badge counter' });
    const back = el('button', { type: 'button', className: 'arrow back', 'aria-label': 'Previous photo', onclick: () => go(at - 1) }, icon('left'));
    const forward = el('button', { type: 'button', className: 'arrow forward', 'aria-label': 'Next photo', onclick: () => go(at + 1) }, icon('right'));
    const enlarge = el('button', { type: 'button', className: 'arrow enlarge', 'aria-label': 'View large', title: 'View large',
        onclick: () => openViewer(items, at) }, icon('expand'));
    const frame = el('div', { className: 'frame', tabIndex: 0, role: 'group', 'aria-label': 'Post preview. Use the left and right arrow keys.' },
        slides, counter, back, forward, enlarge);
    const dots = el('div', { className: 'dots', 'aria-hidden': 'true' });
    const owner = el('b');
    const words = el('p', { className: 'post-caption' });
    const buttons = SHAPES.map(([id, name]) =>
        el('button', { type: 'button', className: 'segment', 'aria-pressed': 'false', onclick: () => onShape(id) }, name));
    const shapes = el('div', { className: 'shapes' }, el('p', { className: 'muted small' }, 'Photo shape'),
        el('div', { className: 'segments', role: 'group', 'aria-label': 'Photo shape' }, ...buttons));
    shapes.hidden = !onShape;

    container.replaceChildren(
        el('div', { className: 'post-header' }, icon('user'), owner),
        frame, dots,
        el('div', { className: 'post-icons', 'aria-hidden': 'true' }, icon('heart'), icon('comment'), icon('send'), icon('bookmark')),
        words, shapes);

    frame.addEventListener('keydown', event => {
        const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (!step || event.altKey) return;
        event.preventDefault();
        go(at + step);
    });
    let startX = null;
    frame.addEventListener('pointerdown', event => { startX = event.target.closest('button') ? null : event.clientX; });
    frame.addEventListener('pointerup', event => {
        if (startX === null) return;
        const moved = event.clientX - startX;
        startX = null;
        if (Math.abs(moved) > 40) go(at + (moved < 0 ? 1 : -1));
    });

    function go(position) {
        if (position < 0 || position >= items.length) return;
        at = position;
        render();
    }

    function render() {
        const total = items.length;
        slides.style.transform = `translateX(${-100 * at}%)`;
        items.forEach((item, index) => {
            const slide = slides.children[index];
            const wanted = Math.abs(index - at) <= 1;  // Only load the photos beside the current one.
            if (wanted && !slide.firstChild) slide.append(largeMedia(item, index === at));
            const video = slide.querySelector('video');
            if (video) index === at ? video.play().catch(() => {}) : video.pause();
            slide.inert = index !== at;
        });
        counter.textContent = `${at + 1}/${total}`;
        counter.hidden = total < 2;
        back.hidden = at === 0;
        forward.hidden = at >= total - 1;
        const shown = Math.min(5, total);
        const start = Math.max(0, Math.min(at - 2, total - shown));
        dots.replaceChildren(...(total < 2 ? [] : Array.from({ length: shown }, (_, index) => {
            const position = start + index;
            const edge = (index === 0 && position > 0) || (index === shown - 1 && position < total - 1);
            return el('i', { className: position === at ? 'on' : edge ? 'edge' : '' });
        })));
    }

    function applyShape() {
        const fixed = SHAPES.find(([id]) => id === shape)?.[2] ?? (shape === 'original' ? null : 1);
        frame.style.aspectRatio = fixed || 1;
        SHAPES.forEach(([id], index) => buttons[index].setAttribute('aria-pressed', id === shape));
        if (fixed || !items.length) return;
        // Original follows the first photo, because one post has one shape.
        const first = slides.firstChild?.firstChild || largeMedia(items[0], false);
        const measure = () => {
            const ratio = (first.naturalWidth || first.videoWidth) / (first.naturalHeight || first.videoHeight);
            if (ratio && shape === 'original') frame.style.aspectRatio = Math.min(LIMITS[1], Math.max(LIMITS[0], ratio));
        };
        first.addEventListener(items[0].kind === 'video' ? 'loadedmetadata' : 'load', measure, { once: true });
        measure();
    }

    const identity = item => (item ? `${item.batch || ''}/${item.id ?? item.name}` : '');

    return {
        /** Show a set. The current photo stays in view if it's still in the set. */
        show(newItems, text, newShape, { restart = false } = {}) {
            const current = identity(items[at]);
            const unchanged = newItems.length === items.length && newItems.every((item, index) => identity(item) === identity(items[index]));
            items = [...newItems];  // A copy, because the caller reorders its own list.
            container.classList.toggle('empty-preview', !items.length);
            if (!unchanged) {
                const kept = items.findIndex(item => identity(item) === current);
                at = restart ? 0 : Math.max(0, kept >= 0 ? kept : Math.min(at, items.length - 1));
                slides.replaceChildren(...items.map(() => el('div', { className: 'slide' })));
            } else if (restart) at = 0;
            render();
            owner.textContent = username();
            this.caption(text);
            shape = newShape;
            applyShape();
        },
        caption(text) {
            words.replaceChildren(el('b', {}, `${username()} `), ...captionNodes(text));
        },
        pause() { slides.querySelectorAll('video').forEach(video => video.pause()); },
    };
}

// Large view

let viewed = [];
let viewedAt = 0;
let moveViewed = null;

/** `onMove(from, to)` reorders `items`. With it, the view has buttons for people who can't drag. */
export function openViewer(items, position, onMove = null) {
    if (!items.length) return;
    viewed = items;
    moveViewed = onMove;
    $('viewerMove').hidden = !onMove;
    showLarge(position);
    $('viewer').showModal();
}

function showLarge(position) {
    if (position < 0 || position >= viewed.length) return;
    viewedAt = position;
    const media = largeMedia(viewed[position], true);
    if (viewed[position].kind === 'video') media.controls = true;
    $('viewerMedia').replaceChildren(media);
    $('viewerName').textContent = `${position + 1} of ${viewed.length} · ${viewed[position].name}`;
    $('viewerBack').hidden = position === 0;
    $('viewerForward').hidden = position === viewed.length - 1;
    $('viewerEarlier').disabled = position === 0;
    $('viewerLater').disabled = position === viewed.length - 1;
}

function moveLarge(step) {
    moveViewed(viewedAt, viewedAt + step);
    showLarge(viewedAt + step);
}

$('viewerBack').addEventListener('click', () => showLarge(viewedAt - 1));
$('viewerForward').addEventListener('click', () => showLarge(viewedAt + 1));
$('viewerEarlier').addEventListener('click', () => moveLarge(-1));
$('viewerLater').addEventListener('click', () => moveLarge(1));
$('viewerClose').addEventListener('click', () => $('viewer').close());
$('viewer').addEventListener('close', () => $('viewerMedia').replaceChildren());
$('viewer').addEventListener('keydown', event => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (step && event.target.tagName !== 'VIDEO') showLarge(viewedAt + step);
});
$('viewer').addEventListener('click', event => { if (event.target.id === 'viewerMedia') $('viewer').close(); });
