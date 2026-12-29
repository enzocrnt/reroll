/* Reroll's motion: the dice when photos are rerolled, and the small animations around the app.
   Locked photos never move, so you can tell they are kept. Settings can turn all of it off. */

const OUT = 'cubic-bezier(.23, 1, .32, 1)';
const IN_OUT = 'cubic-bezier(.77, 0, .175, 1)';

const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const off = () => document.documentElement.dataset.motion === 'off';
const still = () => off() || reduced.matches;
const byId = id => document.getElementById(id);
const between = (low, high) => low + Math.random() * (high - low);
const zoom = () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--scale')) || 1;

/** Every animation starts here. With reduced motion, movement is dropped and fades stay. */
function play(element, frames, options = {}) {
    if (off()) return element.animate([], 0);
    let kept = frames;
    let timing = { duration: 220, easing: OUT, fill: 'backwards', ...options };
    if (reduced.matches) {
        kept = frames.map(({ opacity = 1, offset }) => (offset === undefined ? { opacity } : { opacity, offset }));
        timing = { ...timing, delay: 0, duration: Math.min(timing.duration, 200) };
    }
    return element.animate(kept, timing);
}
const removeAfter = (animation, element) => animation.finished.then(() => element.remove(), () => element.remove());

/** Later items start closer together, so a group reads as one wave. */
const wave = (index, count, total) => (count < 2 ? 0 : total * (index / (count - 1)) ** 0.7);

const centerOf = element => {
    const box = element.getBoundingClientRect();
    return [box.left + box.width / 2, box.top + box.height / 2];
};
function offset(from, to) {
    const scale = zoom();
    return [(to[0] - from[0]) / scale, (to[1] - from[1]) / scale];
}

// Rerolling

/** Put the old photo on top of the new one. It can't be clicked, so the new photo always can. */
function ghost({ li, old }) {
    li.append(old);
    return old;
}

const fadeOld = (slot, options = {}, end = {}) => slot.old
    && removeAfter(play(ghost(slot), [{ opacity: 1 }, { opacity: 0, ...end }], { duration: 160, fill: 'both', ...options }), slot.old);

const styles = {
    /** Quiet, for a different number or kind of files. */
    swap(slots) {
        slots.forEach((slot, index) => {
            const delay = wave(index, slots.length, 120);
            fadeOld(slot, { delay }, { filter: 'blur(3px)' });
            play(slot.tile, [{ opacity: 0, transform: 'scale(.95)' }, { opacity: 1, transform: 'none' }], { duration: 240, delay });
        });
    },

    /** Every photo is a die. It tumbles in a random direction and lands on a new face. */
    dice(slots) {
        for (const slot of slots) {
            const { li, tile, old } = slot;
            li.classList.add('stage');
            const axis = Math.random() < 0.5 ? 'X' : 'Y';
            const turn = Math.random() < 0.5 ? 90 : -90;
            const depth = (axis === 'X' ? tile.offsetHeight : tile.offsetWidth) / 2;
            const options = { duration: 480, delay: between(0, 180), easing: IN_OUT, fill: 'both' };
            const face = angle => ({ transformOrigin: `50% 50% ${-depth}px`, transform: `rotate${axis}(${angle}deg)` });
            if (old) {
                removeAfter(play(ghost(slot), [{ ...face(0), filter: 'brightness(1)' }, { ...face(turn), filter: 'brightness(.45)' }], options), old);
            }
            play(tile, [{ ...face(-turn), filter: 'brightness(.45)' }, { ...face(0), filter: 'brightness(1)' }], options);
            // A turning cube is wider than its face, so it steps back to clear its neighbours.
            play(li, [{ transform: 'scale(1)', easing: 'ease-in-out' }, { transform: 'scale(.8)', easing: 'ease-in-out' }, { transform: 'scale(1)' }],
                { ...options, easing: 'linear', fill: 'none' });
        }
    },

    /** Another date: photos come from the side you moved towards. */
    travel(slots, { direction = 0 }) {
        const start = direction ? `translateX(${direction * 28}px)` : 'translateY(10px)';
        slots.forEach((slot, index) => {
            fadeOld(slot, { duration: 120 }, direction ? { transform: `translateX(${direction * -14}px)` } : {});
            play(slot.tile, [{ opacity: 0, transform: start }, { opacity: 1, transform: 'none' }],
                { duration: 280, delay: wave(index, slots.length, 110) });
        });
    },
};

/** Take the tiles on screen, so they can leave after the grid is redrawn. */
export const takeTiles = grid => [...grid.children].map(li => {
    const tile = li.firstChild;
    for (const animation of li.getAnimations({ subtree: true })) animation.cancel();
    tile.classList.add('ghost');
    tile.inert = true;
    return tile;
});

/** `how.type` is dice, swap or travel. Photos that stay in place don't move. */
export function animateGrid(grid, before, how) {
    if (off()) return;
    const slots = [...grid.children].map((li, index) => ({ li, tile: li.firstChild, old: before[index] || null }))
        .filter(({ tile, old }) => how.type === 'travel' || tile.dataset.id !== old?.dataset.id);
    if (slots.length) styles[how.type](slots, how);
}

/** Wait briefly for new thumbnails, so photos never arrive as empty boxes. */
export const loaded = addresses => Promise.race([
    Promise.allSettled(addresses.map(address => Object.assign(new Image(), { src: address }).decode())),
    new Promise(resolve => setTimeout(resolve, 400)),
]);

const PIPS = { a: '8.5 8.5', b: '15.5 8.5', c: '8.5 12', d: '12 12', e: '15.5 12', f: '8.5 15.5', g: '15.5 15.5' };
const FACES = ['d', 'af', 'adg', 'abfg', 'abdfg', 'abcefg'];
let face = 4;

/** The die on the button turns, and lands on another number. */
export function rollDie(button) {
    const svg = button.querySelector('svg');
    face = (face + 1 + Math.floor(Math.random() * 5)) % 6;
    const dots = [...FACES[face]].map(name => `M${PIPS[name]}v.01`).join('');
    svg.innerHTML = `<rect x="4" y="4" width="16" height="16" rx="4"/><path d="${dots}" stroke-width="2.6"/>`;
    play(svg, [{ transform: 'rotate(-270deg)' }, { transform: 'none' }], { duration: 520 });
}

// Locking and reordering

export function animateLock(tile) {
    play(tile, [{ opacity: 0, transform: 'scale(1.06)' }, { opacity: 1, transform: 'none' }], { duration: 180, pseudoElement: '::after' });
    play(tile.querySelector('.badge.lock'), [{ opacity: 0, transform: 'scale(.8)' }, { opacity: 1, transform: 'none' }], { duration: 180 });
}

/** Reroll was pressed, but everything is locked. */
export function nudgeLocks(grid) {
    if (still()) return;
    for (const badge of grid.querySelectorAll('.badge.lock')) {
        play(badge, ['none', 'translateX(-3px)', 'translateX(3px)', 'translateX(-2px)', 'none'].map(transform => ({ transform })), { duration: 280, easing: 'ease' });
    }
}

const places = (items, key) => new Map(items.map(item => [key(item), item.getBoundingClientRect()]));

/** Redraw a list, then slide what moved from its old place to its new one. */
function slideMoved(items, key, draw, skip = () => false) {
    const before = places(items(), key);
    draw();
    if (still()) return before;
    const scale = zoom();
    for (const item of items()) {
        const from = before.get(key(item));
        if (!from || skip(item)) continue;
        const to = item.getBoundingClientRect();
        const [x, y] = [(from.left - to.left) / scale, (from.top - to.top) / scale];
        if (x || y) play(item, [{ transform: `translate(${x}px, ${y}px)` }, { transform: 'none' }], { duration: 240 });
    }
    return before;
}

export function animateReorder(grid, moved, draw) {
    const tiles = () => [...grid.children].map(li => li.firstChild);
    slideMoved(tiles, tile => tile.dataset.id, draw, tile => tile.dataset.id === String(moved));
}

/** Queue cards: the opened one reveals its caption, and the others make room. */
export function animateCards(list, draw) {
    const cards = () => [...list.children].filter(card => card.dataset.key);
    const old = cards();
    const wasOpen = list.querySelector('.batch.open')?.dataset.key;
    const outer = list.getBoundingClientRect();
    const before = slideMoved(cards, card => card.dataset.key, draw);
    const now = new Set(cards().map(card => card.dataset.key));
    for (const card of old) {
        const box = before.get(card.dataset.key);
        if (off() || now.has(card.dataset.key) || !box.width) continue;
        const scale = zoom();
        card.inert = true;
        Object.assign(card.style, { position: 'absolute', top: `${(box.top - outer.top) / scale}px`, left: 0, right: 0, margin: 0 });
        list.append(card);
        removeAfter(play(card, [{ opacity: 1 }, { opacity: 0, transform: 'scale(.97)' }], { duration: 180, fill: 'both' }), card);
    }
    const open = list.querySelector('.batch.open:not([inert])');
    if (open && open.dataset.key !== wasOpen) {
        play(open.querySelector('.batch-body'), [{ opacity: 0, transform: 'translateY(-8px)' }, { opacity: 1, transform: 'none' }], { duration: 240 });
    }
}

// Saving

/** The set flies into Queue, so you see where it went. Resolves when it lands. */
export async function flyToQueue(grid) {
    if (still()) return;
    const target = centerOf(document.querySelector('[data-go="queue"] .icon'));
    const scale = zoom();
    const tiles = [...grid.children];
    await Promise.all(tiles.map((li, index) => {
        const picture = li.querySelector('img')?.cloneNode();
        if (!picture) return null;
        const box = li.getBoundingClientRect();
        const [x, y] = offset(centerOf(li), target);
        picture.className = 'flying';
        Object.assign(picture.style, { left: `${box.left / scale}px`, top: `${box.top / scale}px`, width: `${box.width / scale}px`, height: `${box.height / scale}px` });
        document.body.append(picture);
        return removeAfter(play(picture, [
            { opacity: 1, transform: 'none' },
            { opacity: 1, offset: 0.8 },
            { opacity: 0, transform: `translate(${x}px, ${y}px) scale(.12)` },
        ], { duration: 520, delay: wave(index, tiles.length, 130), easing: IN_OUT, fill: 'both' }), picture);
    }));
}

export const bumpCount = () => play(byId('queueCount'),
    [{ transform: 'scale(1)' }, { transform: 'scale(1.35)', offset: 0.35 }, { transform: 'scale(1)' }], { duration: 320 });

// Pages, previews and calendars

export const animatePage = page => play(page, [{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }], { duration: 200 });

export function animateMonth(month, direction) {
    play(month, [{ opacity: 0, transform: `translateX(${direction * 24}px)` }, { opacity: 1, transform: 'none' }], { duration: 220 });
}

/** The post preview changes together with the photos. */
export function crossfadeSlide(frame, slides, slide) {
    slides.style.transition = 'none';  // A new set starts in place. It doesn't scroll there.
    requestAnimationFrame(() => { slides.style.transition = ''; });
    if (off() || !slide?.firstChild) return;
    frame.querySelector('.leaving')?.remove();
    slide.classList.add('leaving');
    slide.inert = true;
    slides.after(slide);
    removeAfter(play(slide, [{ opacity: 1, filter: 'blur(0)' }, { opacity: 0, filter: 'blur(4px)' }], { duration: 260, fill: 'both', easing: 'ease' }), slide);
}

/** The large view grows out of what was clicked. */
let pressed = null;
addEventListener('pointerdown', event => { pressed = [event.clientX, event.clientY]; }, true);
addEventListener('keydown', () => { pressed = null; }, true);
export function growFromPress(element) {
    const scale = zoom();
    element.style.transformOrigin = pressed ? `${pressed[0] / scale}px ${pressed[1] / scale}px` : '';
}

export function changeTheme(apply) {
    if (document.startViewTransition && !off()) document.startViewTransition(apply);
    else apply();
}

// The highlight in the menu and in segmented buttons slides to the new choice.

const GROUPS = '.segments, nav';
const CURRENT = '[aria-pressed="true"], [aria-current]';
const highlights = new WeakMap();

function measure(group) {
    const button = group.querySelector(CURRENT);
    if (!button?.offsetWidth) return null;
    return { button, x: button.offsetLeft, y: button.offsetTop, width: button.offsetWidth, height: button.offsetHeight };
}

function slideHighlight(group) {
    const last = highlights.get(group);
    const next = measure(group);
    if (!next) return;
    if (last && !last.animation && last.x === next.x && last.y === next.y && last.width === next.width) return;
    if (last?.animation && last.x === next.x && last.y === next.y && last.button === next.button) return;
    highlights.set(group, next);
    if (!last || still()) return;
    // If it was still sliding, continue from where it was.
    const left = last.animation ? 1 - (last.animation.effect.getComputedTiming().progress ?? 1) : 0;
    const from = { x: last.x + (last.dx || 0) * left, y: last.y + (last.dy || 0) * left };
    next.dx = from.x - next.x;
    next.dy = from.y - next.y;
    if (!next.dx && !next.dy) return;
    next.animation = play(next.button, [
        { transformOrigin: '0 0', transform: `translate(${next.dx}px, ${next.dy}px) scale(${last.width / next.width}, ${last.height / next.height})` },
        { transformOrigin: '0 0', transform: 'none' },
    ], { duration: 220, pseudoElement: '::before' });
}

addEventListener('pointerdown', event => {
    const group = event.target.closest?.(GROUPS);
    if (group && !highlights.get(group)) highlights.set(group, measure(group));
}, true);
new MutationObserver(records => {
    const groups = new Set(records.map(({ target }) => target.closest?.(GROUPS)).filter(Boolean));
    groups.forEach(slideHighlight);
}).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['aria-pressed', 'aria-current'] });
