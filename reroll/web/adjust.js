/* The Adjust photo view: drag to move, drag outside the frame to rotate, zoom, and turn. */

import { $, call, fileUrl, handle, on } from './common.js';
import { PLAIN, fit, place, shapeRatio, sizeOf } from './crop.js';

const MAX_ANGLE = 45;
const MAX_ZOOM = 4;
const SHARP = 720;              // Zooming stops before the frame holds fewer pixels across than this.
const SOFTEST = 1.5;            // Small photos can still be zoomed this far.
const HANDLE = 26;              // How close to the frame's edge a drag resizes instead.
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

let batch = null;               // { key, shape, items, onSave }
let at = 0;
let state = { ...PLAIN };
let photo = null;               // The loaded photo, or null while it loads.
let first = null;               // The first photo's size, for the Original shape.
let fullWidth = 0;
let drag = null;
let sliding = false;
let saving = Promise.resolve();

const current = () => batch.items[at];
const photos = () => batch.items.flatMap((item, index) => (item.kind === 'photo' ? [index] : []));
const ratio = () => shapeRatio(batch.shape, first || [], at === 0 ? state : batch.items[0].adjust);

/** `items` are the batch's files. `onSave(item, adjust)` runs after a photo's framing is saved. */
export async function openAdjust(options, position) {
    batch = options;
    const available = photos();
    if (!available.length) throw new Error('Only photos can be adjusted.');
    first = null;
    $('adjustDialog').showModal();
    show(available.includes(position) ? position : available[0]);
    if (batch.shape === 'original') {
        const [item] = batch.items;
        const media = document.createElement(item.kind === 'video' ? 'video' : 'img');
        media.addEventListener(item.kind === 'video' ? 'loadedmetadata' : 'load', () => { first = sizeOf(media); draw(); });
        media.src = fileUrl(item.kind === 'video' ? 'media' : 'preview', item);
    }
}

function show(position) {
    at = position;
    state = { ...PLAIN, ...current().adjust };
    photo = null;
    fullWidth = 0;
    const image = document.createElement('img');
    image.alt = current().name;
    image.draggable = false;
    const item = current();
    image.addEventListener('load', handle(async () => {
        if (!batch || item !== current()) return;
        photo = image;
        $('adjustPhoto').replaceChildren(image);
        draw();
        const size = await call('get_photo_size', batch.key, item.stored);
        if (batch && item === current()) fullWidth = size?.[0] || 0;
        draw();
    }));
    image.addEventListener('error', () => { if (batch && item === current()) $('adjustTitle').textContent = `This photo can't be opened: ${item.name}`; });
    image.src = fileUrl('preview', item);
    $('adjustPhoto').replaceChildren();
    const all = photos();
    $('adjustTitle').textContent = `Photo ${at + 1} of ${batch.items.length}`;
    $('adjustBack').disabled = at === all[0];
    $('adjustForward').disabled = at === all.at(-1);
    draw();
}

function maxZoom() {
    if (!photo) return MAX_ZOOM;
    const scale = (fullWidth || sizeOf(photo)[0]) / sizeOf(photo)[0];
    return clamp(fit(sizeOf(photo), ratio(), { ...state, zoom: 1 }).largest * scale / SHARP, SOFTEST, MAX_ZOOM);
}

function draw() {
    if (!batch) return;
    const stage = $('adjustStage');
    const shape = ratio();
    const across = Math.min(stage.clientWidth * 0.74, stage.clientHeight * 0.8 * shape);
    Object.assign($('adjustFrame').style, { width: `${across}px`, height: `${across / shape}px` });
    if (photo) {
        const most = maxZoom();
        place(photo, shape, { ...state, zoom: Math.min(state.zoom, Math.max(most, current().adjust?.zoom || 1)) });
        const outline = $('adjustOutline');
        outline.style.cssText = photo.style.cssText;
        $('adjustZoom').max = Math.max(most, state.zoom).toFixed(2);
    }
    if (!sliding || document.activeElement !== $('adjustAngle')) $('adjustAngle').value = state.angle;
    if (document.activeElement !== $('adjustDegrees')) $('adjustDegrees').value = state.angle.toFixed(1);
    $('adjustZoom').value = state.zoom;
    $('adjustZoomText').textContent = `${state.zoom.toFixed(2)}×`;
    $('adjustAngle').setAttribute('aria-valuetext', `${state.angle.toFixed(1)} degrees`);
    $('adjustReset').disabled = !changed();
}

/** The frame's real center. The wanted one is kept while rotating, so going back to 0° restores the photo. */
const settled = () => (photo ? { ...state, ...pick(fit(sizeOf(photo), ratio(), state)) } : { ...state });
const pick = ({ x, y }) => ({ x, y });
const changed = () => {
    const { turn, angle, zoom, x, y } = settled();
    return Boolean(turn || angle || zoom > 1.001 || Math.abs(x - 0.5) > 0.001 || Math.abs(y - 0.5) > 0.001);
};

function set(changes) {
    Object.assign(state, changes);
    state.angle = Math.round(clamp(state.angle, -MAX_ANGLE, MAX_ANGLE) * 10) / 10 || 0;
    state.zoom = clamp(state.zoom, 1, maxZoom());
    draw();
}

/** Save this photo's framing if it's different from before. */
function save() {
    if (!photo) return;
    const [{ key, onSave }, item] = [batch, current()];
    const adjust = changed() ? { ...settled(), ratio: ratio() } : null;
    if (JSON.stringify(adjust) === JSON.stringify(item.adjust || null)) return;
    item.adjust = adjust;
    saving = saving.then(handle(async () => {
        await call('save_adjustment', key, item.stored, adjust);
        onSave(item, adjust);
    }));
}

function go(step) {
    const all = photos();
    const next = all[all.indexOf(at) + step];
    if (next === undefined) return;
    save();
    show(next);
}

// Dragging

/** What a drag does here: resize on the frame's edge, move inside it, rotate outside it. */
function modeAt({ clientX, clientY }) {
    const box = $('adjustFrame').getBoundingClientRect();
    const outside = Math.max(box.left - clientX, clientX - box.right, box.top - clientY, clientY - box.bottom);
    return Math.abs(outside) <= HANDLE / 2 ? 'zoom' : outside < 0 ? 'move' : 'rotate';
}

function fromCenter({ clientX, clientY }) {
    const box = $('adjustFrame').getBoundingClientRect();
    return [clientX - (box.left + box.right) / 2, clientY - (box.top + box.bottom) / 2];
}

/** Move the photo by this many screen pixels. */
function moveBy(start, dx, dy) {
    const radians = (state.turn + state.angle) * Math.PI / 180;
    const [cos, sin] = [Math.cos(radians), Math.sin(radians)];
    const [width, height] = sizeOf(photo);
    const scale = fit([width, height], ratio(), state).across / $('adjustFrame').getBoundingClientRect().width;
    state.x = start.x - (cos * dx + sin * dy) * scale / width;
    state.y = start.y - (-sin * dx + cos * dy) * scale / height;
    Object.assign(state, pick(settled()));
    draw();
}

function startDrag(event) {
    if (!photo || event.button) return;
    const [x, y] = fromCenter(event);
    drag = { mode: modeAt(event), x, y, turned: 0, last: Math.atan2(y, x), start: { ...state, ...(modeAt(event) === 'move' ? pick(settled()) : {}) } };
    $('adjustStage').setPointerCapture(event.pointerId);
    $('adjustStage').classList.add('dragging');
}

function moveDrag(event) {
    if (!drag) {
        $('adjustStage').dataset.mode = modeAt(event);
        return;
    }
    const [x, y] = fromCenter(event);
    if (drag.mode === 'move') moveBy(drag.start, x - drag.x, y - drag.y);
    else if (drag.mode === 'zoom') set({ zoom: drag.start.zoom * Math.hypot(drag.x, drag.y) / Math.max(20, Math.hypot(x, y)) });
    else {
        const now = Math.atan2(y, x);
        const step = now - drag.last;
        drag.turned += (step > Math.PI ? step - 2 * Math.PI : step < -Math.PI ? step + 2 * Math.PI : step) * 180 / Math.PI;
        drag.last = now;
        set({ angle: snap(drag.start.angle + drag.turned) });
    }
}

const snap = angle => (Math.abs(angle) < 0.4 ? 0 : angle);  // Level is easy to find again.

function endDrag() {
    drag = null;
    $('adjustStage').classList.remove('dragging');
}

export function startAdjust() {
    const stage = $('adjustStage');
    stage.addEventListener('pointerdown', startDrag);
    stage.addEventListener('pointermove', moveDrag);
    stage.addEventListener('pointerup', endDrag);
    stage.addEventListener('pointercancel', endDrag);
    stage.addEventListener('wheel', event => {
        event.preventDefault();
        if (photo) set({ zoom: state.zoom * Math.exp(-event.deltaY * 0.0012) });
    }, { passive: false });
    stage.addEventListener('keydown', event => {
        const step = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] }[event.key];
        if (!step || !photo) return;
        event.preventDefault();
        moveBy(settled(), ...step);
    });
    const slider = $('adjustAngle');
    slider.addEventListener('pointerdown', () => { sliding = true; });
    for (const name of ['pointerup', 'pointercancel']) slider.addEventListener(name, () => { sliding = false; draw(); });
    slider.addEventListener('input', () => set({ angle: sliding ? snap(Number(slider.value)) : Number(slider.value) }));
    slider.addEventListener('dblclick', () => set({ angle: 0 }));
    slider.addEventListener('keydown', event => {
        const step = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[event.key];
        if (!step || !event.shiftKey) return;
        event.preventDefault();
        set({ angle: state.angle + step });
    });
    const degrees = $('adjustDegrees');
    degrees.addEventListener('input', () => { if (degrees.value && Number.isFinite(degrees.valueAsNumber)) set({ angle: degrees.valueAsNumber }); });
    degrees.addEventListener('blur', draw);
    $('adjustZoom').addEventListener('input', () => set({ zoom: Number($('adjustZoom').value) }));
    on('adjustLeft', 'click', () => set({ turn: (state.turn + 270) % 360 }));
    on('adjustRight', 'click', () => set({ turn: (state.turn + 90) % 360 }));
    on('adjustReset', 'click', () => set({ ...PLAIN }));
    on('adjustBack', 'click', () => go(-1));
    on('adjustForward', 'click', () => go(1));
    on('adjustDone', 'click', () => $('adjustDialog').close());
    $('adjustDialog').addEventListener('close', () => {
        save();
        batch = photo = drag = null;
        $('adjustPhoto').replaceChildren();
    });
    new ResizeObserver(draw).observe(stage);
}
