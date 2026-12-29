/* The Posted page: a profile-style grid of batches that were posted. */

import { $, app, batchItems, call, el, files, fillSelect, icon, on, pages } from './common.js';
import { croppedThumbnail } from './crop.js';
import { batchName } from './periods.js';
import { createPreview } from './preview.js';

let posts = [];
let openKey = '';
let preview;

const visible = () => posts.filter(post => !$('postedYear').value || post.day.startsWith($('postedYear').value));

function render() {
    const shown = visible();
    if (!shown.some(post => post.key === openKey)) openKey = shown[0]?.key || '';
    $('postedTotal').textContent = posts.length ? `${shown.length} ${shown.length === 1 ? 'post' : 'posts'}` : '';
    $('postedMessage').hidden = posts.length > 0;
    $('postedYear').hidden = !posts.length;
    $('postedGrid').replaceChildren(...shown.map(post => {
        const photo = el('span', { className: 'tile' });
        if (post.media.length) photo.append(croppedThumbnail(batchItems(post)[0], 0.8));
        if (post.count > 1) photo.append(icon('copies'));
        return el('button', { type: 'button', className: 'cover', 'aria-pressed': post.key === openKey,
            'aria-label': `${batchName(post)}, ${files(post.count)}`,
            onclick: () => { openKey = post.key; render(); $('postedGrid').querySelector('[aria-pressed="true"]').focus(); },
        }, photo, el('span', { className: 'small' }, batchName(post)));
    }));
    const post = posts.find(item => item.key === openKey);
    $('postedSide').hidden = !post;
    $('postedLayout').classList.toggle('single', !post);
    if (!post) return;
    preview.show(batchItems(post), post.caption, post.shape, { restart: true });
    const date = post.postedAt && new Date(post.postedAt).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
    $('postedInfo').textContent = files(post.count) + (date ? `, posted ${date}` : '');
}

export function startPosted() {
    preview = createPreview($('postedPreview'));
    on('postedYear', 'change', render);
    on('postedFolder', 'click', () => call('open_batch_folder', openKey));
}

pages.posted = {
    async enter() {
        const { configured, destinationConnected } = app.state;
        posts = configured && destinationConnected ? await call('get_posted') : [];
        const years = [...new Set(posts.map(post => post.day.slice(0, 4)))].sort().reverse();
        const chosen = $('postedYear').value;
        fillSelect($('postedYear'), [['', 'All years'], ...years.map(year => [year, year])], years.includes(chosen) ? chosen : '');
        render();
    },
    leave() { preview.pause(); },
};
