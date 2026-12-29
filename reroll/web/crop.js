/* How a photo is framed: moved, zoomed and rotated. reroll/crop.py does the same math for the post. */

import { SHAPES, el, thumbnail } from './common.js';

export const PLAIN = { turn: 0, angle: 0, zoom: 1, x: 0.5, y: 0.5 };
const LIMITS = [0.8, 1.91];  // The tallest and widest shapes Instagram shows.
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

export const sizeOf = media => [media.naturalWidth || media.videoWidth || 0, media.naturalHeight || media.videoHeight || 0];

/** A post's width divided by its height. "Original" follows the first photo, because one post has one shape. */
export function shapeRatio(shape, [width, height] = [], adjust = null) {
    if (shape !== 'original') return SHAPES.find(([id]) => id === shape)?.[2] || 1;
    if (!width || !height) return 1;
    return clamp(adjust?.turn % 180 ? height / width : width / height, ...LIMITS);
}

/** The frame inside a photo. It never leaves the photo, so there are no empty corners. */
export function fit([width, height], ratio, { turn, angle, zoom, x, y }) {
    const radians = (turn + angle) * Math.PI / 180;
    const [cos, sin] = [Math.abs(Math.cos(radians)), Math.abs(Math.sin(radians))];
    const largest = Math.min(width / (cos + sin / ratio), height / (sin + cos / ratio));
    const across = largest / zoom;
    const down = across / ratio;
    const halfX = (across * cos + down * sin) / 2 / width;
    const halfY = (across * sin + down * cos) / 2 / height;
    return { across, down, largest, x: Math.max(halfX, Math.min(x, 1 - halfX)), y: Math.max(halfY, Math.min(y, 1 - halfY)) };
}

/** Position a loaded photo inside a box that has this ratio. */
export function place(media, ratio, adjust) {
    const size = sizeOf(media);
    if (!adjust || !size[0]) {
        media.removeAttribute('style');
        return;
    }
    const { across, down, x, y } = fit(size, ratio, adjust);
    const [wide, tall] = [size[0] / across * 100, size[1] / down * 100];
    Object.assign(media.style, {
        position: 'absolute', maxWidth: 'none', width: `${wide}%`, height: `${tall}%`,
        left: `${50 - x * wide}%`, top: `${50 - y * tall}%`,
        transformOrigin: `${x * 100}% ${y * 100}%`, transform: `rotate(${adjust.turn + adjust.angle}deg)`,
    });
}

/** A small photo in a box with this ratio, framed the way it will be posted. */
export function croppedThumbnail(item, ratio) {
    const media = thumbnail(item);
    if (!item.adjust) return media;
    media.addEventListener('load', () => place(media, ratio, item.adjust));
    return el('span', { className: 'cropped' }, media);
}
